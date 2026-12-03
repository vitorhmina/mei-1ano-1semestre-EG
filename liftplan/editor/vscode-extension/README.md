# LiftPlan for VS Code

Editor support for LiftPlan (`.lp`) files:

- **Highlighting** of keywords, types, days, units, strings and comments (TextMate grammar in `syntaxes/`).
- **Errors as you type**: syntax errors, semantic errors (names, types, units, exercise attributes) and dead code warnings, underlined where they are and listed in *Problems*.
- **Outline**: program > routines > weeks > days > sessions, plus the global variables and exercises.
- **Volume above each session**: the volume range from the static analysis, e.g. `Volume: 1800 to 5060 kg`.

The extension does no analysis of its own. It sends the open file to `python -m liftplan editor` (in [`liftplan/editor/__init__.py`](../__init__.py)) and shows the JSON it gets back, so the editor always agrees with the command line. There's no language server: one Python process per change, 300 ms after you stop typing.

## Run it

Needs Node.js, VS Code, and Python with Lark (`pip install lark`).

```bash
cd liftplan/editor/vscode-extension
npm install
npm run compile
```

In Windows PowerShell, if it says "running scripts is disabled", use `npm.cmd` instead of `npm`.

Then open this folder in VS Code and press **F5**. A second VS Code window opens on `examples/`; open any `.lp` file there. `editor_demo.lp` is made for showing the extension: it lists edits to try live at the bottom.

If `python` isn't the Python with Lark, set **LiftPlan: Python Path** (`liftplan.pythonPath`) in the settings.
