"""What the window talks to: serves the interface (ui/), saves settings and passes commands to the lights.

Glimt.exe starts this hidden and it leaves together with it.
To use a browser instead:  python engine/panel.py   ->  http://127.0.0.1:8765  (from this computer only)
"""
import ctypes
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import claude_link  # noqa: E402
import daemon  # noqa: E402
import desk_led  # noqa: E402
import laptop_kb as lk  # noqa: E402
import lights  # noqa: E402
from common import CONFIG_PATH, LOG_PATH, UI, language, load_json, save_json, version  # noqa: E402
from strip import Strip  # noqa: E402

PORT = 8765
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}
REPO = "Kaanahmet070/glimt"
STARTUP = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup", "Glimt keyboard effect.lnk")
LOCK = threading.Lock()  # the keyboard library and the preview renderer are not made for several threads
BOARD = None
RENDER = lk.Renderer()


def _com_home():
    """Requests come on short-lived threads; this one keeps Windows audio (COM) set up for all of them."""
    ctypes.windll.ole32.CoInitializeEx(None, 0)
    threading.Event().wait()


threading.Thread(target=_com_home, daemon=True).start()


def board():
    global BOARD
    BOARD = BOARD or lk.Board()
    return BOARD


def rgb(v):
    c = [max(0, min(255, int(x))) for x in v]
    if len(c) != 3:
        raise ValueError("colour")
    return c


def save_laptop(change):
    """Store only the keyboard section, leaving everything else in the file as it is."""
    cfg = load_json(CONFIG_PATH, None)
    if not cfg:
        raise ValueError("config")
    cur = cfg.setdefault("laptop", {})
    for key in ("ambient", "effects"):
        if key in change:
            cur[key] = change[key]
    if cur.get("ambient", {}).get("effect") not in lk.EFFECTS:
        raise ValueError("effect")
    save_json(CONFIG_PATH, cfg)
    return cur


def set_startup(on):
    if not on:
        if os.path.exists(STARTUP):
            os.remove(STARTUP)
        return
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    q = lambda s: "'" + s.replace("'", "''") + "'"
    script = os.path.join(HERE, "laptop_kb.py")
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({q(STARTUP)});"
                    f"$s.TargetPath={q(pyw)};$s.Arguments={q(chr(34) + script + chr(34) + ' engine')};"
                    f"$s.WorkingDirectory={q(HERE)};$s.Save()"], timeout=20, creationflags=0x08000000)


# ---------------------------------------------------------------- what is happening right now
SAY = {"": ("All quiet", "Her şey sakin"), "wait": ("Claude is waiting for you", "Claude cevabını bekliyor"),
       "wait_urgent": ("Claude is still waiting for you", "Claude hâlâ cevabını bekliyor"),
       "wait_late": ("Claude has been waiting a long time", "Claude uzun süredir bekliyor"), "done": ("Finished", "İş bitti"),
       "ack": ("Message received", "Mesajın alındı"), "error": ("An error stopped the work", "Bir hata işi durdurdu"),
       "other": ("Trying out an effect", "Bir efekt deneniyor")}
EVENT = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) event (\w+) \((.*?)\)")


def events():
    """The last part of the log as (time, action, session), oldest first."""
    try:
        with open(LOG_PATH, "rb") as f:
            f.seek(max(0, os.path.getsize(LOG_PATH) - 65536))
            lines = f.read().decode("utf-8", "ignore").splitlines()
    except OSError:
        return []
    return [(time.mktime(time.strptime(m[1], "%Y-%m-%d %H:%M:%S")), m[2], m[3]) for m in map(EVENT.match, lines) if m]


def current(evs=None):
    """The signal on the lights now, worked out from the log the same way the engine does it."""
    cfg = load_json(CONFIG_PATH, {})
    fx, now, name, since = cfg.get("effects", {}), time.time(), "", 0
    if daemon.daemon_running():
        waiting, last = {}, None
        for at, action, session in (events() if evs is None else evs):
            if now - at > 8 * 3600:
                continue
            if action == "wait":
                waiting.setdefault(session, at)
            elif action == "stop":
                waiting, last = {}, None
            elif action in ("ack", "restore"):
                waiting.pop(session, None)
            if action in ("done", "ack", "error") and fx.get(action, {}).get("enabled", True):
                last = (action, at)
            elif action == "preview":
                last = ("other", at)
        if last and now - last[1] < fx.get(last[0], {}).get("duration", 8) + 1.5:
            name, since = last
        elif waiting:
            since, w = min(waiting.values()), cfg["wait"]
            gone = now - since
            name = "wait_late" if gone >= w["calm_seconds"] + w["urgent_minutes"] * 60 else \
                "wait_urgent" if gone >= w["calm_seconds"] else "wait"
    return {"signal": name, "text": SAY[name][language(cfg) == "tr"], "since": since, "seconds": now - since if since else 0,
            "color": fx.get(name, {}).get("color")}


def newest():
    """The newest release on GitHub, compared with this one."""
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",
                                     headers={"User-Agent": "Glimt", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=6) as r:
            tag = json.loads(r.read())["tag_name"].lstrip("v")
        number = lambda v: [int(x) for x in re.findall(r"\d+", v)]
        return {"version": version(), "latest": tag, "newer": number(tag) > number(version())}
    except (OSError, ValueError, KeyError):
        return {"version": version(), "error": True}


def check(entry):
    """Is this light there? Raises with the reason if not."""
    kind = entry.get("kind")
    if kind == "strip":
        Strip(load_json(CONFIG_PATH, {})).status()
    elif kind == "keyboard":
        import razer_keyboard
        with razer_keyboard.Keyboard():
            pass
    elif kind == "laptop":
        with LOCK:
            board().stored()
    else:
        lights.test(entry)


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

    def _local(self):
        """Only this computer's own address is accepted, so no other website can pose as the panel."""
        return (self.headers.get("Host") or "").split(":")[0] in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self._local():
            return self._send(403, {"error": "forbidden"})
        if self.path == "/api/signal":
            return self._send(200, current())
        name = "index.html" if self.path == "/" else self.path[1:]
        if re.fullmatch(r"(js/)?[a-z]+\.(html|css|js)", name) and os.path.exists(os.path.join(UI, name)):
            with open(os.path.join(UI, name), "rb") as f:
                data = f.read()
                if name == "index.html":
                    data = data.replace(b'lang="en"', f'lang="{language()}"'.encode(), 1)
                return self._send(200, data, TYPES[os.path.splitext(name)[1]] + "; charset=utf-8")
        if self.path == "/api/version":
            return self._send(200, {"version": version()})
        if self.path == "/api/update":  # only when the user asks
            return self._send(200, newest())
        if self.path == "/api/config":
            return self._send(200, load_json(CONFIG_PATH, {}))
        if self.path == "/api/claude":
            return self._send(200, {"state": claude_link.state()})
        if self.path == "/api/lights":  # every kind of light that can be added
            good, bad = lights.kinds()
            pick = lambda v: v.get(language(), v.get("en", "")) if isinstance(v, dict) else str(v or "")
            return self._send(200, {"broken": bad, "kinds": [
                {"key": k, "name": pick(m.NAME), "about": pick(getattr(m, "ABOUT", "")), "help": pick(getattr(m, "HELP", "")),
                 "events": hasattr(m.Light, "signal"), "built_in": m.BUILT_IN,
                 "fields": [{**f, "label": pick(f.get("label", f["key"])), "hint": pick(f.get("hint", ""))} for f in m.FIELDS]}
                for k, m in good.items()]})
        if self.path == "/api/laptop":
            try:
                with LOCK:
                    st = board().stored()
            except OSError:
                return self._send(200, {"missing": True})
            lang = language()
            fx = [{"key": k, "name": n[lang], "sub": d[lang], "defaults": p} for k, (_, n, d, p) in lk.EFFECTS.items()]
            return self._send(200, {**st, "running": lk.running(), "effects": fx, "startup": os.path.exists(STARTUP)})
        if self.path == "/api/status":
            evs = events()
            shown = [{"at": at, "action": a} for at, a, _ in evs if a in ("done", "ack", "error", "wait")]
            return self._send(200, {**current(evs), "running": daemon.daemon_running(), "desk": desk_led.state(),
                                    "events": shown[-30:][::-1]})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        self.t_start = time.time()
        # only accept requests from this panel page (blocks other websites from poking the lights)
        if self.headers.get("X-Panel") != "1" or not self._local():
            return self._send(403, {"error": "forbidden"})
        try:
            body = self._body()
        except ValueError:
            return self._send(400, {"error": "bad json"})
        if self.path == "/api/config":
            if not isinstance(body, dict) or "effects" not in body:
                return self._send(400, {"error": "invalid config"})
            save_json(CONFIG_PATH, body)
            return self._send(200, {"ok": True})
        if self.path in ("/api/lang", "/api/lights"):  # saved on their own, like the switches below
            cfg = load_json(CONFIG_PATH, None)
            if not cfg:
                return self._send(400, {"error": "config"})
            if self.path == "/api/lang" and body.get("lang") in ("tr", "en"):
                cfg["lang"] = body["lang"]
            elif isinstance(body.get("lights"), list) and all(isinstance(x, dict) for x in body["lights"]):
                cfg["lights"] = body["lights"]
            else:
                return self._send(400, {"error": "bad value"})
            save_json(CONFIG_PATH, cfg)
            return self._send(200, {"ok": True})
        if self.path == "/api/lights/test":
            try:
                found = check(body)
            except Exception as e:  # shown to the user as the reason it did not work
                silent = isinstance(e, (ConnectionRefusedError, TimeoutError)) or "10061" in str(e) or "timed out" in str(e)
                why = ("nothing answered at that address", "bu adreste yanıt veren yok")[language() == "tr"] if silent else str(e)
                return self._send(200, {"error": why or e.__class__.__name__})
            return self._send(200, {"ok": True, **(found or {})})
        if self.path == "/api/lights/folder":
            os.makedirs(lights.USER_DIR, exist_ok=True)
            os.startfile(lights.USER_DIR)
            return self._send(200, {"ok": True})
        if self.path == "/api/claude":
            try:
                claude_link.connect() if body.get("on") else claude_link.disconnect()
            except (OSError, ValueError, AttributeError, TypeError) as e:
                return self._send(200, {"error": str(e), "state": "unreadable"})
            return self._send(200, {"ok": True, "state": claude_link.state()})
        if self.path == "/api/device":  # one switch, saved on its own
            cfg = load_json(CONFIG_PATH, None)
            if not cfg or body.get("name") not in ("strip", "keyboard", "desk", "laptop"):
                return self._send(400, {"error": "unknown device"})
            cfg.setdefault(body["name"], {})["enabled"] = bool(body.get("on"))
            save_json(CONFIG_PATH, cfg)
            return self._send(200, {"ok": True})
        if self.path == "/api/preview":
            daemon.deliver({"action": "preview", "effect": body.get("effect"),
                        "seconds": float(body.get("seconds", 6)), "session": "panel"})
            return self._send(200, {"ok": True})
        if self.path == "/api/tune":
            try:
                color, desk = rgb(body["color"]), rgb(body["desk_color"])
                laptop = rgb(body.get("laptop_color") or color)
            except (KeyError, TypeError, ValueError):
                return self._send(400, {"error": "bad colour"})
            fresh = not daemon.daemon_running()
            daemon.deliver({"action": "tune", "color": color, "desk_color": desk, "laptop_color": laptop})
            while fresh and not daemon.daemon_running() and time.time() - self.t_start < 4:
                time.sleep(0.05)  # so the next change does not start a second engine
            return self._send(200, {"ok": True})
        if self.path == "/api/tune_stop":
            daemon.deliver({"action": "tune_stop"})
            return self._send(200, {"ok": True})
        if self.path == "/api/laptop/frames":  # small live previews, drawn by the same code as the keyboard
            try:
                saved, t = dict(body.get("effects") or {}), float(body.get("t", 0))
                with LOCK:
                    return self._send(200, {k: [[round(v) for v in c] for c in RENDER.frame(k, saved, t)] for k in lk.EFFECTS})
            except (TypeError, ValueError, AttributeError):
                return self._send(400, {"error": "bad settings"})
        if self.path == "/api/laptop/demo":
            kind = "wake" if body.get("kind") == "wake" else "zones"
            threading.Thread(target=lk.demo, args=(kind,), daemon=True).start()
            return self._send(200, {"ok": True})
        if self.path == "/api/laptop":
            try:
                with LOCK:
                    if "colors" in body:  # the same place Control Center keeps them
                        colors = [rgb(c) for c in body["colors"]][:3]
                        board().store_colors(colors)
                        if not lk.running():
                            board().forget()
                            board().show(colors)
                    if "sleep" in body:
                        board().store_sleep(bool(body["sleep"]), int(body["seconds"]))
                    if "ambient" in body or "effects" in body:
                        save_laptop(body)
                if "startup" in body:
                    set_startup(bool(body["startup"]))
                lk.refresh()
            except (KeyError, TypeError, ValueError) as e:
                return self._send(400, {"error": str(e)})
            return self._send(200, {"ok": True})
        if self.path == "/api/desk_release":
            return self._send(200, {"state": desk_led.release(load_json(CONFIG_PATH, {})) or "off"})
        if self.path == "/api/send":
            action = body.get("action")
            if action not in ("done", "ack", "error", "wait", "restore", "stop"):
                return self._send(400, {"error": "unknown action"})
            daemon.deliver({"action": action, "session": "panel"})
            return self._send(200, {"ok": True})
        self._send(404, {"error": "not found"})


def follow(pid):
    """Leave when Glimt.exe is gone, even if it was ended by force."""
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if h:
        k.WaitForSingleObject(ctypes.c_void_p(h), 0xFFFFFFFF)
    os._exit(0)


def main():
    arg = lambda name, d: int(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else d
    port, parent = arg("--port", PORT), arg("--parent", 0)
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    if parent:
        threading.Thread(target=follow, args=(parent,), daemon=True).start()
    url = f"http://127.0.0.1:{port}"
    if sys.stdout:  # there is none when Glimt runs it hidden
        print(f"Glimt is running at {url}  (close this window to stop it)")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    srv.serve_forever()


if __name__ == "__main__":
    main()
