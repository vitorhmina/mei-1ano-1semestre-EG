import * as vscode from "vscode";
import { spawn } from "node:child_process";
import * as path from "node:path";
import { setTimeout, clearTimeout } from "node:timers";

// What `python -m liftplan editor` sends back (liftplan/editor/__init__.py).
// Positions are 1-based like Lark's, so we take 1 off for VS Code.
interface Span {
  line: number;
  column: number;
  end_line: number;
  end_column: number;
}

interface LiftPlanDiagnostic extends Span {
  message: string;
  phase: string;            // "syntax", "semantic" or "dead code"
  severity: string;         // "error" or "warning"
}

interface LiftPlanSymbol {
  name: string;
  detail: string;
  kind: string;
  range: Span;
  selection: Span;
  children: LiftPlanSymbol[];
}

interface SessionVolume extends Span {
  text: string;
}

interface Result {
  diagnostics: LiftPlanDiagnostic[];
  symbols: LiftPlanSymbol[];
  volumes: SessionVolume[];
}

const languageId = "liftplan";

// The icon of each entry in the outline.
const symbolKinds: Record<string, vscode.SymbolKind> = {
  package: vscode.SymbolKind.Package,
  module: vscode.SymbolKind.Module,
  namespace: vscode.SymbolKind.Namespace,
  class: vscode.SymbolKind.Class,
  event: vscode.SymbolKind.Event,
  method: vscode.SymbolKind.Method,
  variable: vscode.SymbolKind.Variable,
  constant: vscode.SymbolKind.Constant,
};

// The last answer for each open file, so the outline and the volumes don't
// start Python again for a version we've already analysed.
const results = new Map<string, { version: number; result: Promise<Result> }>();

// VS Code calls this when a .lp file is opened.
export function activate(context: vscode.ExtensionContext) {
  const diagnostics = vscode.languages.createDiagnosticCollection(languageId);
  const pending = new Map<string, ReturnType<typeof setTimeout>>();
  const volumesChanged = new vscode.EventEmitter<void>();
  context.subscriptions.push(diagnostics, volumesChanged);

  // Wait until typing stops for a moment, not a Python process per keystroke.
  function schedule(document: vscode.TextDocument) {
    if (document.languageId !== languageId) return;
    const uri = document.uri.toString();
    const timer = pending.get(uri);
    if (timer) clearTimeout(timer);
    pending.set(uri, setTimeout(async () => {
      pending.delete(uri);
      await publishDiagnostics(document, context, diagnostics);
      volumesChanged.fire();
    }, 300));
  }

  context.subscriptions.push(
    vscode.workspace.onDidOpenTextDocument(schedule),
    vscode.workspace.onDidChangeTextDocument(event => schedule(event.document)),
    vscode.workspace.onDidCloseTextDocument(document => {
      const uri = document.uri.toString();
      const timer = pending.get(uri);
      if (timer) clearTimeout(timer);
      pending.delete(uri);
      results.delete(uri);
      diagnostics.delete(document.uri);
    }),
    // the Outline panel
    vscode.languages.registerDocumentSymbolProvider(languageId, {
      provideDocumentSymbols: async document => {
        try {
          return (await analyse(document, context)).symbols.map(toDocumentSymbol);
        } catch {
          return [];
        }
      },
    }),
    // the volume above each session
    vscode.languages.registerCodeLensProvider(languageId, {
      onDidChangeCodeLenses: volumesChanged.event,
      provideCodeLenses: async document => {
        if (!vscode.workspace.getConfiguration("liftplan").get<boolean>("showVolumes", true)) return [];
        try {
          return (await analyse(document, context)).volumes.map(volume =>
            new vscode.CodeLens(toRange(volume), { title: volume.text, command: "" }));
        } catch {
          return [];
        }
      },
    }),
  );

  for (const document of vscode.workspace.textDocuments) {
    schedule(document);
  }
}

/** Analyse a version of a document once, however many features ask for it. */
function analyse(document: vscode.TextDocument, context: vscode.ExtensionContext): Promise<Result> {
  const uri = document.uri.toString();
  const known = results.get(uri);
  if (known && known.version === document.version) return known.result;
  const result = runPython(document.getText(), context).then(out => JSON.parse(out) as Result);
  results.set(uri, { version: document.version, result });
  result.catch(() => results.delete(uri));        // try again next time
  return result;
}

// The extension lives in liftplan/editor/vscode-extension, so the repository
// root (where `python -m liftplan` works) is three folders up.
function runPython(text: string, context: vscode.ExtensionContext): Promise<string> {
  const python = vscode.workspace.getConfiguration("liftplan").get<string>("pythonPath", "python");
  const root = path.resolve(context.extensionPath, "..", "..", "..");
  return new Promise((resolve, reject) => {
    const child = spawn(python, ["-m", "liftplan", "editor"], { cwd: root });
    let stdout = "";
    let stderr = "";
    child.stdout.setEncoding("utf8").on("data", chunk => stdout += chunk);
    child.stderr.setEncoding("utf8").on("data", chunk => stderr += chunk);
    child.on("error", reject);
    child.on("close", code => code === 0
      ? resolve(stdout)
      : reject(new Error(stderr || `python -m liftplan editor stopped with code ${code}`)));
    child.stdin.end(text, "utf8");
  });
}

// Underline the errors and warnings.
async function publishDiagnostics(document: vscode.TextDocument, context: vscode.ExtensionContext,
                                  collection: vscode.DiagnosticCollection) {
  const version = document.version;
  try {
    const result = await analyse(document, context);
    if (document.isClosed || document.version !== version) return;
    collection.set(document.uri, result.diagnostics.map(item => {
      const diagnostic = new vscode.Diagnostic(
        toRange(item),
        item.message,
        item.severity === "warning" ? vscode.DiagnosticSeverity.Warning : vscode.DiagnosticSeverity.Error,
      );
      diagnostic.source = `LiftPlan (${item.phase})`;
      if (item.phase === "dead code") diagnostic.tags = [vscode.DiagnosticTag.Unnecessary];
      return diagnostic;
    }));
  } catch (error) {
    vscode.window.showErrorMessage(
      `LiftPlan: could not run Python (${String(error)}). Check the liftplan.pythonPath setting.`);
  }
}

// Our positions count from 1, VS Code's from 0.
function toRange(span: Span): vscode.Range {
  return new vscode.Range(span.line - 1, span.column - 1, span.end_line - 1, span.end_column - 1);
}

// One entry of the outline, with everything under it.
function toDocumentSymbol(item: LiftPlanSymbol): vscode.DocumentSymbol {
  const symbol = new vscode.DocumentSymbol(
    item.name, item.detail, symbolKinds[item.kind] ?? vscode.SymbolKind.Object,
    toRange(item.range), toRange(item.selection));
  symbol.children = item.children.map(toDocumentSymbol);
  return symbol;
}
