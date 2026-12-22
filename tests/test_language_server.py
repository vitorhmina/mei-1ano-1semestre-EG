"""The language server, driven over stdin/stdout the way an editor drives it."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Editor:
    """Just enough of an LSP client to talk to `python -m liftplan editor`."""

    def __init__(self):
        self.process = subprocess.Popen([sys.executable, "-m", "liftplan", "editor"], cwd=ROOT,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.next_id = 0
        self.notifications = []

    def send(self, message):
        # LSP messages are JSON-RPC with an HTTP-like header in front: the header
        # says how many bytes of JSON follow, so the reader knows where one
        # message ends and the next begins
        body = json.dumps({"jsonrpc": "2.0", **message}).encode()
        self.process.stdin.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
        self.process.stdin.flush()

    def receive(self):
        length = None
        while (line := self.process.stdout.readline().strip()):
            name, _, value = line.decode().partition(":")
            if name.lower() == "content-length":
                length = int(value)
        return json.loads(self.process.stdout.read(length))

    def request(self, method, params):
        # a request has an id and gets a response with the same id; meanwhile the
        # server may send notifications of its own (publishDiagnostics), which we
        # keep for later
        self.next_id += 1
        self.send({"id": self.next_id, "method": method, "params": params})
        while True:
            message = self.receive()
            if message.get("id") == self.next_id and "method" not in message:
                return message.get("result")
            if "method" in message:
                self.notifications.append(message)

    def notify(self, method, params):
        self.send({"method": method, "params": params})

    def diagnostics(self, uri):
        """The diagnostics published last for a file."""
        while not any(n["method"] == "textDocument/publishDiagnostics"
                      and n["params"]["uri"] == uri for n in self.notifications):
            self.notifications.append(self.receive())
        found = [n for n in self.notifications if n["method"] == "textDocument/publishDiagnostics"
                 and n["params"]["uri"] == uri]
        self.notifications.clear()
        return found[-1]["params"]["diagnostics"]

    def open(self, uri, text):
        self.notify("textDocument/didOpen", {"textDocument": {
            "uri": uri, "languageId": "liftplan", "version": 1, "text": text}})

    def close(self):
        self.request("shutdown", None)
        self.notify("exit", None)
        self.process.wait(timeout=10)


def start():
    editor = Editor()
    editor.request("initialize", {"processId": None, "rootUri": None, "capabilities": {}})
    editor.notify("initialized", {})
    return editor


def test_valid_program_has_outline_and_volumes():
    editor = start()
    uri = "file:///leg_day.lp"
    try:
        editor.open(uri, (ROOT / "examples" / "leg_day.lp").read_text(encoding="utf-8"))
        assert editor.diagnostics(uri) == []
        symbols = editor.request("textDocument/documentSymbol", {"textDocument": {"uri": uri}})
        assert len(symbols) == 1 and symbols[0]["children"]
        lenses = editor.request("textDocument/codeLens", {"textDocument": {"uri": uri}})
        titles = [lens["command"]["title"] for lens in lenses]
        assert "Volume: 1800 to 5060 kg" in titles          # the session
        assert "Week volume: 1800 to 5060 kg" in titles     # its week (the only one)
    finally:
        editor.close()


def test_errors_follow_the_edits():
    editor = start()
    uri = "file:///semantic_errors.lp"
    try:
        text = (ROOT / "examples" / "semantic_errors.lp").read_text(encoding="utf-8")
        editor.open(uri, text)
        assert any(d["severity"] == 1 for d in editor.diagnostics(uri))

        editor.notify("textDocument/didChange", {
            "textDocument": {"uri": uri, "version": 2},
            "contentChanges": [{"text": (ROOT / "examples" / "leg_day.lp").read_text(encoding="utf-8")}]})
        assert editor.diagnostics(uri) == []

        editor.notify("textDocument/didChange", {
            "textDocument": {"uri": uri, "version": 3},
            "contentChanges": [{"text": "program {"}]})
        [error] = editor.diagnostics(uri)
        assert error["source"] == "LiftPlan (syntax)"
    finally:
        editor.close()


def at(uri, line, character):
    """Request params for a position; line and character count from 0, as in LSP."""
    return {"textDocument": {"uri": uri}, "position": {"line": line, "character": character}}


def test_definition_references_highlight_and_hover():
    # leg_day.lp: `squat_weight` is declared on line 12 and read on line 18
    # (0-based: 11 and 17), where it can be 70 to 105 kg over the three rounds
    editor = start()
    uri = "file:///leg_day.lp"
    try:
        editor.open(uri, (ROOT / "examples" / "leg_day.lp").read_text(encoding="utf-8"))
        [location] = editor.request("textDocument/definition", at(uri, 17, 55))
        assert location["range"]["start"] == {"line": 11, "character": 24}

        found = editor.request("textDocument/references", {**at(uri, 17, 55), "context": {"includeDeclaration": True}})
        assert sorted(r["range"]["start"]["line"] + 1 for r in found) == [12, 15, 18, 20, 20, 22, 22]

        marks = editor.request("textDocument/documentHighlight", at(uri, 17, 55))
        kinds = {m["range"]["start"]["line"] + 1: m["kind"] for m in marks}
        assert kinds[12] == 3 and kinds[15] == 3 and kinds[18] == 2      # 3 = Write, 2 = Read

        hover = editor.request("textDocument/hover", at(uri, 17, 55))
        assert "var squat_weight : float" in hover["contents"]["value"]
        assert "Value here: 70.0 to 105.0" in hover["contents"]["value"]

        # off any name: nothing to show
        assert editor.request("textDocument/hover", at(uri, 0, 0)) is None
    finally:
        editor.close()


def test_quick_fixes():
    editor = start()
    uri = "file:///warnings.lp"
    try:
        editor.open(uri, (ROOT / "examples" / "warnings.lp").read_text(encoding="utf-8"))
        editor.diagnostics(uri)
        # line 13 (0-based 12): `bench = 62.5;`, replaced before anyone reads it
        params = {"textDocument": {"uri": uri},
                  "range": {"start": {"line": 12, "character": 0}, "end": {"line": 12, "character": 0}},
                  "context": {"diagnostics": []}}
        [action] = editor.request("textDocument/codeAction", params)
        assert action["title"] == "Remove this assignment"
        [edit] = action["edit"]["changes"][uri]
        assert edit["range"] == {"start": {"line": 12, "character": 0}, "end": {"line": 13, "character": 0}}

        # a typo in an exercise name: the fix puts the right name in its place
        editor.notify("textDocument/didChange", {
            "textDocument": {"uri": uri, "version": 2},
            "contentChanges": [{"text": 'program P { exercise Squat { category: "legs" }\n'
                                        'routine R { week 1 { monday { session "S" {\n'
                                        'do Sqaut sets 1 reps 1;\n} } } } }'}]})
        [error] = editor.diagnostics(uri)
        params["range"] = error["range"]
        [action] = editor.request("textDocument/codeAction", params)
        assert action["title"] == "Change 'Sqaut' to 'Squat'" and action["isPreferred"]
        [edit] = action["edit"]["changes"][uri]
        assert edit["newText"] == "Squat"
        assert edit["range"] == {"start": {"line": 2, "character": 3}, "end": {"line": 2, "character": 8}}
    finally:
        editor.close()
