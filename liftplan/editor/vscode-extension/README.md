# LiftPlan for VS Code

Editor support for LiftPlan (`.lp`) files:

- **Highlighting** of keywords, types, days, units, strings and comments (TextMate grammar in `syntaxes/`).
- **Errors as you type**: syntax errors, semantic errors (names, types, units, exercise attributes) and dead code warnings, underlined where they are and listed in *Problems*.
- **Outline**: program > routines > weeks > days > sessions, plus the global variables and exercises.
- **Volume above each session**: the volume range from the static analysis, e.g. `Volume: 1800 to 5060 kg`.

The extension does no analysis of its own. It starts the LiftPlan language server, `python -m liftplan editor` ([`liftplan/editor/server.py`](../server.py)), and connects VS Code to it over LSP. The server uses the same code as the command line, so the editor always agrees with it. Any other editor with an LSP client can use the same server: associate `.lp` files with that command.

## Run it

Needs Node.js, VS Code, and Python 3.9+ with Lark and pygls (`pip install lark pygls`).

```bash
cd liftplan/editor/vscode-extension
npm install
npm run compile
```

In Windows PowerShell, if it says "running scripts is disabled", use `npm.cmd` instead of `npm`.

Then open this folder in VS Code and press **F5**. A second VS Code window opens on `examples/`; open any `.lp` file there. `editor_demo.lp` is made for showing the extension: it lists edits to try live at the bottom.

If `python` isn't the Python with Lark and pygls, set **LiftPlan: Python Path** (`liftplan.pythonPath`) in the settings.
