"""LiftPlan language server (LSP), for VS Code or any other editor that speaks LSP.

    python -m liftplan editor

talks LSP over stdin/stdout. It answers with what `analyze` (in __init__.py)
finds in the open file: errors and warnings, the outline, and the volume of
each session as a code lens.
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
        tags=[types.DiagnosticTag.Unnecessary] if item["phase"] == "dead code" else None,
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


def main():
    server.start_io()
