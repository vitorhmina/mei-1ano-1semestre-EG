import * as vscode from "vscode";
import * as path from "node:path";
import { LanguageClient, LanguageClientOptions, ServerOptions } from "vscode-languageclient/node";

// The extension only starts the LiftPlan language server
// (`python -m liftplan editor`, in liftplan/editor/server.py) and connects VS Code
// to it. Errors, outline and volumes all come from the server.
//
// This is the "client" half of LSP. vscode-languageclient does the work: it
// starts the server process, sends it every open/change/close of a .lp file,
// and turns its answers into VS Code diagnostics, outline entries and code
// lenses. So there is no LiftPlan logic in TypeScript at all; another editor
// only needs its own (equally small) client for the same server.
let client: LanguageClient | undefined;

export async function activate(context: vscode.ExtensionContext) {
  const python = vscode.workspace.getConfiguration("liftplan").get<string>("pythonPath", "python");
  // The extension lives in liftplan/editor/vscode-extension, so the repository
  // root (where `python -m liftplan` works) is three folders up.
  const root = path.resolve(context.extensionPath, "..", "..", "..");
  const server = { command: python, args: ["-m", "liftplan", "editor"], options: { cwd: root } };
  // `run` and `debug` are the same: we have no separate debug mode for the server
  const serverOptions: ServerOptions = { run: server, debug: server };

  const clientOptions: LanguageClientOptions = {
    // which documents the server cares about: .lp files (the "liftplan" language
    // is declared in package.json, together with the TextMate grammar)
    documentSelector: [{ scheme: "file", language: "liftplan" }],
    // middleware sits between VS Code and the server; here it lets a VS Code
    // setting hide the code lenses without the server having to know about it
    middleware: {
      // the volume above each session can be turned off in the settings
      provideCodeLenses: (document, token, next) =>
        vscode.workspace.getConfiguration("liftplan").get<boolean>("showVolumes", true)
          ? next(document, token)
          : [],
    },
  };

  client = new LanguageClient("liftplan", "LiftPlan", serverOptions, clientOptions);
  context.subscriptions.push(client);
  try {
    await client.start();
  } catch (error) {
    vscode.window.showErrorMessage(
      `LiftPlan: could not start the language server (${String(error)}). ` +
      "Check the liftplan.pythonPath setting and that lark and pygls are installed.");
  }
}

export async function deactivate() {
  await client?.stop();
  client = undefined;
}
