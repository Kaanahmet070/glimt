"""Run with:  python -m unittest discover tests      (no lights needed: they are played by small stand-ins)"""
import http.server
import json
import os
import re
import shutil
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))
import common  # noqa: E402

TMP = tempfile.mkdtemp()  # never the user's own settings
common.DATA, common.LOG_PATH = TMP, os.path.join(TMP, "glimt.log")
common.CONFIG_PATH, common.DEVICE_PATH = os.path.join(TMP, "config.json"), os.path.join(TMP, "device.json")
shutil.copyfile(os.path.join(ROOT, "config.example.json"), common.CONFIG_PATH)
import claude_link  # noqa: E402
import daemon  # noqa: E402
import lights  # noqa: E402
from effects import Effect  # noqa: E402

CFG = common.load_json(common.CONFIG_PATH, {})


def until(what, seconds=4):
    end = time.time() + seconds
    while time.time() < end:
        if what():
            return True
        time.sleep(0.02)
    return False


class FakeOpenRGB(threading.Thread):
    """Speaks protocol version 1 for one 2x3 keyboard with two modes."""

    def __init__(self):
        super().__init__(daemon=True)
        self.s = socket.create_server(("127.0.0.1", 0))
        self.port, self.seen = self.s.getsockname()[1], []
        self.first = [(1, 2, 3)] * 6

    def description(self):
        text = lambda t: struct.pack("<H", len(t) + 1) + t.encode() + b"\0"
        mode = lambda n: text(n) + struct.pack("<i8I", 0, 0, 0, 0, 0, 0, 0, 0, 0) + struct.pack("<H", 1) + bytes([9, 9, 9, 0])
        self.modes = [mode("Direct"), mode("Wave")]
        d = struct.pack("<i", 5) + b"".join(text(t) for t in ("Board", "Corsair", "", "", "", ""))
        d += struct.pack("<Hi", 2, 1) + b"".join(self.modes)
        d += struct.pack("<H", 1) + text("Keys") + struct.pack("<i3I", 2, 6, 6, 6)
        d += struct.pack("<H", 32) + struct.pack("<2I", 2, 3) + struct.pack("<6I", 0, 1, 2, 3, 4, 0xFFFFFFFF)
        d += struct.pack("<H", 6) + b"".join(text(f"k{i}") + struct.pack("<I", i) for i in range(6))
        d += struct.pack("<H", 6) + b"".join(bytes(c) + b"\0" for c in self.first)
        return struct.pack("<I", len(d) + 4) + d

    def run(self):
        c, _ = self.s.accept()
        f = c.makefile("rb")
        while True:
            head = f.read(16)
            if len(head) < 16:
                return
            dev, kind, size = struct.unpack("<III", head[4:])
            body = f.read(size)
            self.seen.append((kind, body))
            answer = {40: struct.pack("<I", 4), 0: struct.pack("<I", 1), 1: self.description()}.get(kind)
            if answer is not None:
                notice = b"ORGB" + struct.pack("<III", 0, 100, 0)
                c.sendall(notice + b"ORGB" + struct.pack("<III", dev, kind, len(answer)) + answer)


class Lights(unittest.TestCase):
    def test_every_kind_loads(self):
        good, bad = lights.kinds()
        self.assertEqual(bad, {})
        self.assertLessEqual({"wled", "openrgb", "webhook"}, set(good))

    def test_own_light_and_a_broken_one(self):
        lights.USER_DIR = os.path.join(TMP, "lights")
        os.makedirs(lights.USER_DIR, exist_ok=True)
        shutil.copy(os.path.join(ROOT, "examples", "my_light.py"), lights.USER_DIR)
        with open(os.path.join(lights.USER_DIR, "oops.py"), "w") as f:
            f.write("NAME = ")
        good, bad = lights.kinds()
        self.assertFalse(good["my_light"].BUILT_IN)
        self.assertIn("SyntaxError", bad["oops.py"])
        os.remove(os.path.join(lights.USER_DIR, "oops.py"))

    def test_openrgb_shows_and_puts_back(self):
        srv = FakeOpenRGB()
        srv.start()
        all_lights = lights.Lights({"lights": [{"kind": "openrgb", "name": "t", "settings": {"port": srv.port}}]})
        all_lights.show(Effect("wait", CFG), time.time() - 2)
        self.assertTrue(until(lambda: sum(k == 1050 for k, _ in srv.seen) > 5))
        shown = next(b for k, b in srv.seen if k == 1050)
        self.assertEqual(len(shown), 4 + 2 + 6 * 4)
        self.assertEqual(struct.unpack("<IH", shown[:6]), (len(shown), 6))
        all_lights.show(None)
        self.assertTrue(until(lambda: srv.seen[-1][0] == 1101))
        self.assertEqual(srv.seen[-1][1][4:], struct.pack("<i", 1) + srv.modes[1])  # the mode it was in
        self.assertEqual(srv.seen[-2][1][6:10], bytes([1, 2, 3, 0]))  # and its colours
        self.assertTrue(until(lambda: not all_lights.busy()))
        all_lights.close()

    def test_wled_and_webhook(self):
        got = []

        class Web(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def answer(self, body=b"{}"):
                self.send_response(200), self.send_header("Content-Length", str(len(body))), self.end_headers()
                self.wfile.write(body)

            def do_GET(self): self.answer(b'{"leds": {"count": 600}}')

            def do_POST(self):
                got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.answer()
        web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Web)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        host = f"127.0.0.1:{web.server_address[1]}"
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp.bind(("127.0.0.1", 0))
        udp.settimeout(3)
        lights.kinds()[0]["wled"].PORT = udp.getsockname()[1]
        all_lights = lights.Lights({"lights": [{"kind": "wled", "settings": {"host": host}},
                                               {"kind": "webhook", "settings": {"url": f"http://{host}/hook"}}]})
        all_lights.show(Effect("done", CFG), time.time())
        a, b = udp.recv(2000), udp.recv(2000)
        self.assertEqual((a[:4], len(a), b[:4], len(b)), (bytes([4, 2, 0, 0]), 4 + 1440, bytes([4, 2, 1, 224]), 4 + 360))
        all_lights.show(None)
        all_lights.close()
        last = a
        udp.settimeout(0.3)
        try:
            while True:
                last = udp.recv(2000)
        except OSError:
            pass
        self.assertEqual(last[:2], bytes([4, 0]))  # back to its own effect
        self.assertEqual([g["signal"] for g in got], ["done", "normal"])
        web.shutdown()

    def test_a_missing_light_is_quiet(self):
        all_lights = lights.Lights({"lights": [{"kind": "openrgb", "name": "gone", "settings": {"port": 1}}, {"kind": "nothing"}]})
        all_lights.show(Effect("wait", CFG), time.time())
        self.assertTrue(until(lambda: os.path.exists(common.LOG_PATH) and "gone" in open(common.LOG_PATH, encoding="utf-8").read(), 8))
        all_lights.close()


class ClaudeCode(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        claude_link.SETTINGS = os.path.join(self.folder, ".claude", "settings.json")

    def test_connect_and_disconnect_leave_the_rest_alone(self):
        mine = {"model": "x", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "my own"}]}]}}
        os.makedirs(os.path.dirname(claude_link.SETTINGS))
        with open(claude_link.SETTINGS, "w") as f:
            json.dump(mine, f)
        self.assertEqual(claude_link.state(), "off")
        claude_link.connect()
        claude_link.connect()  # twice must not add it twice
        self.assertEqual(claude_link.state(), "connected")
        with open(claude_link.SETTINGS) as f:
            self.assertEqual(len(json.load(f)["hooks"]["Stop"]), 2)
        claude_link.disconnect()
        with open(claude_link.SETTINGS) as f:
            self.assertEqual(json.load(f), mine)

    def test_new_file(self):
        claude_link.connect()
        self.assertEqual(claude_link.state(), "connected")

    def test_unreadable_file_is_never_overwritten(self):
        os.makedirs(os.path.dirname(claude_link.SETTINGS))
        with open(claude_link.SETTINGS, "w") as f:
            f.write("{ not json")
        self.assertEqual(claude_link.state(), "unreadable")
        with self.assertRaises(ValueError):
            claude_link.connect()
        self.assertEqual(open(claude_link.SETTINGS).read(), "{ not json")

    def test_hook_events(self):
        for event, want in [({"hook_event_name": "Stop"}, "done"), ({"hook_event_name": "UserPromptSubmit"}, "ack"),
                            ({"hook_event_name": "Notification", "notification_type": "permission_prompt"}, "wait"),
                            ({"hook_event_name": "Notification", "notification_type": "idle_prompt"}, None),
                            ({"hook_event_name": "PostToolUse"}, "restore")]:
            self.assertEqual(daemon.action_for_hook(event), want)


class Project(unittest.TestCase):
    def test_effects_stay_in_range(self):
        for name in CFG["effects"]:
            e = Effect(name, CFG)
            for t in range(60):
                for p in (0, 0.5, 1):
                    self.assertTrue(all(0 <= c <= 255 for c in e.rgb(t / 10, p, 1.8)))

    def test_example_settings_are_neutral(self):
        self.assertFalse(any(CFG[k]["enabled"] for k in ("strip", "keyboard", "desk", "laptop")))
        self.assertEqual((CFG["desk"]["address"], CFG.get("ip")), ("", None))

    def test_every_text_has_turkish(self):
        folder = os.path.join(ROOT, "ui", "js")

        def read(n):
            with open(os.path.join(folder, n), encoding="utf-8") as f:
                return f.read()
        known = json.loads(read("turkish.js").split("=", 1)[1].strip().rstrip(";"))
        used = {m for n in os.listdir(folder) for m in re.findall(r'\bL\("([^"]+)"', read(n))}
        self.assertEqual(used - set(known), set())


if __name__ == "__main__":
    unittest.main()
