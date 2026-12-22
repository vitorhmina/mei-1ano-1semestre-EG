"""LiftPlan language server (LSP), for VS Code or any other editor that speaks LSP.

    python -m liftplan editor

talks LSP over stdin/stdout. It answers with what `analyze` (in __init__.py)
finds in the open file: errors and warnings with their quick fixes, the
outline, the volume of each session and week as a code lens, and, for the
name under the cursor, its definition, its references and a hover.

A short reminder of how LSP works (report, section 9.1): the editor (client)
and this process (server) exchange JSON-RPC messages over stdin/stdout. There
are two kinds:

- notifications, which need no answer: the editor tells us a file was opened
  (didOpen), changed (didChange) or closed (didClose). For diagnostics LSP
  uses a *push* model: we answer a change by sending a publishDiagnostics
  notification of our own, whenever we're ready;
- requests, which do need an answer: the editor asks for the outline
  (documentSymbol), the code lenses (codeLens), the quick fixes for a line
  (codeAction), or something about the name under the cursor (definition,
  references, documentHighlight, hover), and waits for the result.

pygls does the protocol part (reading and writing messages, keeping the text
of each open file up to date); we only write one function per feature.
Because the protocol is the same for every editor, this one server works for
VS Code, Neovim, Emacs, ... and only the small client differs.
"""
from lsprotocol import types
from pygls.lsp.server import LanguageServer

from . import analyze

server = LanguageServer("liftplan", "0.2.0")

SYMBOL_KINDS = {
    "package": types.SymbolKind.Package,
    "module": types.SymbolKind.Module,
    "namespace": types.SymbolKind.Namespace,
    "class": types.SymbolKind.Class,
    "event": types.SymbolKind.Event,
    "method": types.SymbolKind.Method,
    "variable": types.SymbolKind.Variable,
    "constant": types.SymbolKind.Constant,
}

# The last answer for each open file, so the outline and the code lenses don't
# analyse again a version we've already analysed.
results = {}


def result_for(ls, uri):
    document = ls.workspace.get_text_document(uri)
    known = results.get(uri)
    if known is None or known[0] != document.version:
        known = (document.version, analyze(document.source))
        results[uri] = known
    return known[1]


def to_range(span):
    """Our positions count from 1, LSP's from 0."""
    # (LSP counts columns in UTF-16 code units; for the ASCII our programs are
    # written in that's the same as characters)
    return types.Range(
        start=types.Position(span["line"] - 1, span["column"] - 1),
        end=types.Position(span["end_line"] - 1, span["end_column"] - 1),
    )


def to_diagnostic(item):
    return types.Diagnostic(
        range=to_range(item),
        message=item["message"],
        severity=(types.DiagnosticSeverity.Warning if item["severity"] == "warning"
                  else types.DiagnosticSeverity.Error),
        source=f"LiftPlan ({item['phase']})",
        tags=[types.DiagnosticTag.Unnecessary] if item["phase"] in ("dead code", "unused value") else None,
    )


def to_symbol(item):
    return types.DocumentSymbol(
        name=item["name"],
        detail=item["detail"],
        kind=SYMBOL_KINDS.get(item["kind"], types.SymbolKind.Object),
        range=to_range(item["range"]),
        selection_range=to_range(item["selection"]),
        children=[to_symbol(child) for child in item["children"]],
    )


def contains(item, position):
    """Is an LSP position (from 0) on this name? The column just after the
    name counts too: that's where the cursor is after typing it."""
    return (item["line"] - 1 == position.line
            and item["column"] - 1 <= position.character <= item["end_column"] - 1)


def name_at(ls, params):
    """The entry of `names` under the cursor, or None."""
    found = [item for item in result_for(ls, params.text_document.uri)["names"]
             if contains(item, params.position)]
    return found[0] if found else None


def same_target(ls, uri, item):
    """Every name that refers to the same declaration (the declaration included)."""
    if item is None or item["target"] is None:
        return []
    return [other for other in result_for(ls, uri)["names"] if other["target"] == item["target"]]


def to_edit(edit):
    return types.TextEdit(range=to_range(edit), new_text=edit["new_text"])


def publish_diagnostics(ls, uri):
    document = ls.workspace.get_text_document(uri)
    ls.text_document_publish_diagnostics(types.PublishDiagnosticsParams(
        uri=uri,
        version=document.version,
        diagnostics=[to_diagnostic(item) for item in result_for(ls, uri)["diagnostics"]],
    ))


@server.feature(types.TEXT_DOCUMENT_DID_OPEN)
def did_open(ls: LanguageServer, params: types.DidOpenTextDocumentParams):
    publish_diagnostics(ls, params.text_document.uri)


# didChange gets the new text already applied by pygls (the workspace keeps
# every open document), so we just analyse the latest version again
@server.feature(types.TEXT_DOCUMENT_DID_CHANGE)
def did_change(ls: LanguageServer, params: types.DidChangeTextDocumentParams):
    publish_diagnostics(ls, params.text_document.uri)


@server.feature(types.TEXT_DOCUMENT_DID_CLOSE)
def did_close(ls: LanguageServer, params: types.DidCloseTextDocumentParams):
    uri = params.text_document.uri
    results.pop(uri, None)
    ls.text_document_publish_diagnostics(types.PublishDiagnosticsParams(uri=uri, diagnostics=[]))


@server.feature(types.TEXT_DOCUMENT_DOCUMENT_SYMBOL)
def document_symbols(ls: LanguageServer, params: types.DocumentSymbolParams):
    return [to_symbol(item) for item in result_for(ls, params.text_document.uri)["symbols"]]


@server.feature(types.TEXT_DOCUMENT_CODE_LENS)
def code_lenses(ls: LanguageServer, params: types.CodeLensParams):
    """The volume range above each session. The empty command makes it a label."""
    return [types.CodeLens(range=to_range(volume),
                           command=types.Command(title=volume["text"], command=""))
            for volume in result_for(ls, params.text_document.uri)["volumes"]]


@server.feature(types.TEXT_DOCUMENT_DEFINITION)
def definition(ls: LanguageServer, params: types.DefinitionParams):
    """Ctrl+click on a name: jump to where it is declared."""
    uri = params.text_document.uri
    declarations = [other for other in same_target(ls, uri, name_at(ls, params))
                    if other["role"] == "definition"]
    return [types.Location(uri=uri, range=to_range(d)) for d in declarations] or None


@server.feature(types.TEXT_DOCUMENT_REFERENCES)
def references(ls: LanguageServer, params: types.ReferenceParams):
    """Find all references: every use of the name under the cursor."""
    uri = params.text_document.uri
    found = same_target(ls, uri, name_at(ls, params))
    if not params.context.include_declaration:
        found = [other for other in found if other["role"] != "definition"]
    return [types.Location(uri=uri, range=to_range(other)) for other in found]


# Highlight: VS Code marks the other uses of the name under the cursor, with
# a different colour where the variable gets a value (Write) and where it is
# only read (Read).
HIGHLIGHT_KINDS = {"definition": types.DocumentHighlightKind.Write,
                   "write": types.DocumentHighlightKind.Write,
                   "read": types.DocumentHighlightKind.Read}


@server.feature(types.TEXT_DOCUMENT_DOCUMENT_HIGHLIGHT)
def highlight(ls: LanguageServer, params: types.DocumentHighlightParams):
    found = same_target(ls, params.text_document.uri, name_at(ls, params))
    return [types.DocumentHighlight(range=to_range(other), kind=HIGHLIGHT_KINDS[other["role"]])
            for other in found]


@server.feature(types.TEXT_DOCUMENT_HOVER)
def hover(ls: LanguageServer, params: types.HoverParams):
    """The box shown when the mouse stays on a name (markdown)."""
    item = name_at(ls, params)
    if item is None or not item["hover"]:
        return None
    return types.Hover(contents=types.MarkupContent(kind=types.MarkupKind.Markdown, value=item["hover"]),
                       range=to_range(item))


# The lightbulb. The editor asks for the actions of a range of lines (where
# the cursor is); we offer the fixes of our diagnostics that touch that range.
@server.feature(types.TEXT_DOCUMENT_CODE_ACTION,
                types.CodeActionOptions(code_action_kinds=[types.CodeActionKind.QuickFix]))
def code_actions(ls: LanguageServer, params: types.CodeActionParams):
    uri = params.text_document.uri
    first, last = params.range.start.line + 1, params.range.end.line + 1
    actions = []
    for item in result_for(ls, uri)["diagnostics"]:
        if item["end_line"] < first or item["line"] > last:
            continue
        for fix in item.get("fixes", []):
            actions.append(types.CodeAction(
                title=fix["title"],
                kind=types.CodeActionKind.QuickFix,
                diagnostics=[to_diagnostic(item)],
                # "did you mean" is almost surely what was meant: Ctrl+. applies it directly
                is_preferred=fix["title"].startswith("Change "),
                edit=types.WorkspaceEdit(changes={uri: [to_edit(e) for e in fix["edits"]]}),
            ))
    return actions


def main():
    # stdio is the simplest transport: the editor starts us as a child process
    # and talks through our stdin/stdout. That's also why nothing in here may
    # print(): anything on stdout would be read as a broken LSP message.
    server.start_io()
