"""Lights anyone can add. Every .py file in this folder, and every one in data/lights/, is a kind of light.

A kind is a module with NAME, ABOUT, FIELDS and a class Light; docs/ADD-A-LIGHT.md explains each part.
Every configured light runs in its own thread with its own clock, so a slow or missing one never
holds up the others.
"""
import glob
import importlib.util
import os
import threading
import time

from common import DATA, log

USER_DIR = os.path.join(DATA, "lights")
RETRY = 5.0  # seconds before trying a light that could not be reached again
_cache = {}  # path -> (modified, module or error text)


def positions(n):
    """n points in a row as distances from the middle: 0 = centre, 1 = the ends."""
    return [abs((i + 0.5) / n - 0.5) * 2 for i in range(n)] if n > 1 else [0.15]


def kinds():
    """({key: module}, {file name: what is wrong with it})"""
    good, bad = {}, {}
    for folder in (os.path.dirname(os.path.abspath(__file__)), USER_DIR):
        for path in sorted(glob.glob(os.path.join(folder, "*.py"))):
            key = os.path.splitext(os.path.basename(path))[0]
            if key.startswith("_") or key in good:
                continue
            stamp = os.path.getmtime(path)
            if _cache.get(path, (0,))[0] != stamp:
                try:
                    spec = importlib.util.spec_from_file_location(f"light_{key}", path)
                    m = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(m)
                    for part in ("NAME", "FIELDS", "Light"):
                        getattr(m, part)
                    m.BUILT_IN = folder != USER_DIR
                    _cache[path] = (stamp, m)
                except Exception as e:  # somebody else's file: report it, never fall over it
                    _cache[path] = (stamp, f"{e.__class__.__name__}: {e}")
            m = _cache[path][1]
            if isinstance(m, str):
                bad[os.path.basename(path)] = m
            else:
                good[key] = m
    return good, bad


def make(entry):
    module = kinds()[0].get(entry.get("kind"))
    if not module:
        raise ValueError(f"unknown kind of light: {entry.get('kind')}")
    s = {f["key"]: f.get("default", "") for f in module.FIELDS}
    s.update({k: v for k, v in (entry.get("settings") or {}).items() if v not in ("", None)})
    return module.Light(s)


def frame(light, rgb, t, brightness=1.0):
    """The colours for every point of a light. rgb is an effect's rgb(t, position, gamma)."""
    at = getattr(light, "positions", None) or positions(getattr(light, "points", 1))
    gamma = getattr(light, "gamma", 1.8)
    return [tuple(int(c * brightness) for c in rgb(t, p, gamma)) for p in at]


class Worker(threading.Thread):
    def __init__(self, entry):
        super().__init__(daemon=True)
        self.entry = entry
        self.target = None  # (Effect, start)
        self.closing = False
        self.active = False
        self.news = threading.Event()

    def show(self, eff, start):
        new = (eff, start) if eff else None
        if (new and new[0]) is not (self.target and self.target[0]):
            self.target = new
            self.news.set()

    def close(self):
        self.closing = True
        self.news.set()

    def _say(self, what):
        log(f"light '{self.entry.get('name') or self.entry.get('kind')}': {what}")

    def run(self):
        light, told, shown = None, False, None
        brightness = float(self.entry.get("brightness", 1))
        while not self.closing:
            target = self.target
            if not target:
                light, shown = self._drop(light), None
                self.news.wait(1)
                self.news.clear()
                continue
            eff, start = target
            self.active = True
            try:
                if not light:
                    light = make(self.entry)
                    light.open()
                    told = False
                began = time.time()
                if hasattr(light, "signal"):  # wants to know what happened, not every frame
                    if shown is not eff:
                        shown = eff
                        light.signal(eff.name, tuple(eff.color))
                    self.news.wait(0.5)
                    self.news.clear()
                else:
                    light.show(frame(light, eff.rgb, began - start, brightness))
                    time.sleep(max(0.002, 1 / getattr(light, "fps", 25) - (time.time() - began)))
            except Exception as e:
                if not told:
                    self._say(f"not reachable ({e.__class__.__name__}: {e})")
                    told = True
                light = self._drop(light)
                self.news.wait(RETRY)
                self.news.clear()
        self._drop(light)

    def _drop(self, light):
        if light:
            try:
                if hasattr(light, "signal"):
                    light.signal("", None)
                light.close()
            except Exception as e:
                self._say(f"did not close cleanly ({e.__class__.__name__}: {e})")
        self.active = False
        return None


class Lights:
    """All the lights from the "lights" list in the settings."""

    def __init__(self, cfg):
        self.workers = []
        self.entries = None
        self.configure(cfg)

    def configure(self, cfg):
        entries = [e for e in cfg.get("lights", []) if e.get("enabled", True)]
        if entries == self.entries:
            return
        self.close(0)
        self.entries = entries
        self.workers = [Worker(e) for e in entries]
        for w in self.workers:
            w.start()

    def show(self, eff, start=0):
        for w in self.workers:
            w.show(eff, start)

    def busy(self):
        return any(w.active for w in self.workers)

    def close(self, wait=3):
        for w in self.workers:
            w.close()
        for w in self.workers:
            if wait:
                w.join(wait)


def test(entry):
    """Light it up for a moment. Raises if it cannot be reached."""
    light = make(entry)
    light.open()
    try:
        if hasattr(light, "signal"):
            light.signal("done", (0, 255, 0))
            time.sleep(1.5)
            light.signal("", None)
            return
        start = time.time()
        wave = lambda t, p, g: tuple(c * max(0.0, 1 - abs(p - t * 1.2 + 0.3) * 2) ** g for c in (255, 190, 120))
        while time.time() - start < 1.6:
            light.show(frame(light, wave, time.time() - start, float(entry.get("brightness", 1))))
            time.sleep(1 / getattr(light, "fps", 25))
    finally:
        light.close()
