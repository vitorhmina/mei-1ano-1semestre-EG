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
        assert lenses and all(lens["command"]["title"].startswith("Volume: ") for lens in lenses)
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
