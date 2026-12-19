"""Efekt Paneli: efektleri ayarlayip deneyebilecegin yerel web paneli.

Calistir:  python panel.py   (ya da "panel.bat" dosyasina cift tikla)
Adres:     http://127.0.0.1:8765   (sadece bu bilgisayardan erisilebilir)
"""
import json
import os
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import govee_signal as gs  # noqa: E402

PORT = 8765
HTML_PATH = os.path.join(HERE, "panel.html")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            with open(HTML_PATH, "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if self.path == "/api/config":
            return self._send(200, gs.load_json(gs.CONFIG_PATH, {}))
        if self.path == "/api/status":
            out = {"running": gs.daemon_running()}
            try:
                with open(gs.LOG_PATH, encoding="utf-8") as f:
                    out["log"] = f.read().splitlines()[-12:]
            except OSError:
                out["log"] = []
            return self._send(200, out)
        self._send(404, {"error": "not found"})

    def do_POST(self):
        # only accept requests from this panel page (blocks other websites from poking the lights)
        if self.headers.get("X-Panel") != "1":
            return self._send(403, {"error": "forbidden"})
        try:
            body = self._body()
        except ValueError:
            return self._send(400, {"error": "bad json"})
        if self.path == "/api/config":
            if not isinstance(body, dict) or "effects" not in body:
                return self._send(400, {"error": "invalid config"})
            tmp = gs.CONFIG_PATH + ".tmp"
            gs.save_json(tmp, body)
            os.replace(tmp, gs.CONFIG_PATH)
            return self._send(200, {"ok": True})
        if self.path == "/api/preview":
            gs.deliver({"action": "preview", "effect": body.get("effect"),
                        "seconds": float(body.get("seconds", 6)), "session": "panel"})
            return self._send(200, {"ok": True})
        if self.path == "/api/send":
            action = body.get("action")
            if action not in ("done", "ack", "error", "wait", "restore", "stop"):
                return self._send(400, {"error": "unknown action"})
            gs.deliver({"action": action, "session": "panel"})
            return self._send(200, {"ok": True})
        self._send(404, {"error": "not found"})


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://127.0.0.1:{PORT}"
    print(f"Efekt Paneli acik: {url}  (kapatmak icin bu pencereyi kapat)")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    srv.serve_forever()


if __name__ == "__main__":
    main()
