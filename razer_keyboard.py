"""Razer keyboard signals via the local Razer Chroma SDK REST API (Synapse).

Never touches Synapse profiles or settings: we open a temporary Chroma "app"
session, show colours, then close it. When the session closes (or if this
process dies: Synapse drops sessions with no heartbeat after ~15 s), Synapse
puts the keyboard back on the user's own lighting.
"""
import json
import time
import urllib.request

SDK_URL = "http://localhost:54235/razer/chromasdk"
OFF = (0, 0, 0)


def _req(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method,
                               headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=3) as resp:
        return json.loads(resp.read() or b"{}")


def scale(rgb, f):
    return tuple(int(c * f) for c in rgb)


class Keyboard:
    def __init__(self, title="Claude Signals"):
        self.title = title
        self.uri = None
        self.last_beat = 0.0

    def __enter__(self):
        init = _req("POST", SDK_URL, {
            "title": self.title,
            "description": "Claude Code status lights (temporary)",
            "author": {"name": "local", "contact": "none"},
            "device_supported": ["keyboard"],
            "category": "application",
        })
        self.uri = init["uri"]
        time.sleep(1.2)  # Synapse needs a moment before a new session's effects show
        self.last_beat = time.time()
        return self

    def __exit__(self, *exc):
        if self.uri:
            try:
                _req("DELETE", self.uri)  # hand the keyboard back to Synapse
            except OSError:
                pass
            self.uri = None

    def color(self, rgb):
        r, g, b = rgb
        _req("PUT", self.uri + "/keyboard",
             {"effect": "CHROMA_STATIC", "param": {"color": r | (g << 8) | (b << 16)}})
        self.last_beat = time.time()

    def heartbeat(self):
        if time.time() - self.last_beat > 5:
            _req("PUT", self.uri + "/heartbeat")
            self.last_beat = time.time()

    def blink(self, rgb, times, on_s, off_s):
        self.color(OFF)
        time.sleep(0.15)
        for _ in range(times):
            self.color(rgb)
            time.sleep(on_s)
            self.color(OFF)
            time.sleep(off_s)


def _bgr(rgb):
    r, g, b = rgb
    return r | (g << 8) | (b << 16)


def _custom(self, grid):
    """Per-key frame: grid is 6 rows x 22 columns of (r, g, b)."""
    _req("PUT", self.uri + "/keyboard",
         {"effect": "CHROMA_CUSTOM", "param": [[_bgr(c) for c in row] for row in grid]})
    self.last_beat = time.time()


Keyboard.custom = _custom
