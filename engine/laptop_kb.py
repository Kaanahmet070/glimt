"""Laptop keyboard light (Clevo / Monster Tulpar, 3 zones) through Control Center's own driver library.

Two layers, drawn by one small background process (the "engine"):
  - the keyboard's own look: the colour stored by Control Center, or one of the effects below
  - Claude signals on top, sent by daemon.py; afterwards the keyboard's own look returns

  python engine/laptop_kb.py engine        # started automatically when there is something to show
  python engine/laptop_kb.py info          # stored colour, sleep timer, engine state
  python engine/laptop_kb.py sleep on|off [seconds]
  python engine/laptop_kb.py stop

Only keyboard-light commands are ever sent (103 = light, 121/0x18 = light sleep timer). The same library
also drives the fans and power modes, so no other command number may be added here.
"""
import ctypes as C
import json
import os
import socket
import subprocess
import sys
import time

import common
from common import CONFIG_PATH
from keyboard_effects import EFFECTS, Renderer, ease, mix, scale

DLL = r"C:\Program Files (x86)\ControlCenter\InsydeDCHU.dll"
ADDR = ("127.0.0.1", 47825)
DEFAULTS = {"enabled": False, "zones": 3, "fps": 10, "wake": True, "gamma": 1.4, "colors": {},
            "ambient": {"on": False, "effect": "aurora"}, "effects": {}}


def settings(cfg=None):
    if cfg is None:
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                cfg = json.load(f)
        except (OSError, ValueError):
            return None
    return {**DEFAULTS, **cfg.get("laptop", {})}


def log(msg):
    common.log(f"laptop: {msg}")


# ======================================================================= the hardware
class Board:
    LIGHT, MISC = 103, 121

    def __init__(self):
        self.d = C.CDLL(DLL)
        buf = C.POINTER(C.c_ubyte)
        self.d.ReadAppSettings.argtypes = self.d.WriteAppSettings.argtypes = [C.c_int, C.c_int, C.c_int, buf]
        self.d.SetDCHU_Data.argtypes = [C.c_int, buf, C.c_int]
        self.last = [None] * 3

    def _read(self, offset, n):
        b = (C.c_ubyte * n)()
        self.d.ReadAppSettings(2, offset, n, b)
        return list(b)

    def _store(self, offset, values):
        self.d.WriteAppSettings(2, offset, len(values), (C.c_ubyte * len(values))(*values))

    def _send(self, command, value):
        self.d.SetDCHU_Data(command, (C.c_ubyte * 4)(*value.to_bytes(4, "little")), 4)

    # --- what Control Center has stored (it shows the same values)
    def stored(self):
        on, h, m, s = self._read(36, 4)
        return {"colors": [self._read(o, 3) for o in (81, 85, 89)], "lit": bool(self._read(84, 1)[0]),
                "sleep": bool(on), "seconds": h * 3600 + m * 60 + s}

    def store_colors(self, colors):
        for offset, c in zip((81, 85, 89), colors):
            self._store(offset, [max(0, min(255, int(v))) for v in c])

    def store_sleep(self, on, seconds):
        seconds = max(5, min(3600, int(seconds)))
        self._store(37, [seconds // 3600, seconds // 60 % 60, seconds % 60])
        self._store(36, [1 if on else 0])
        self.arm_sleep({"sleep": on, "seconds": seconds})

    # --- temporary, nothing is stored
    def arm_sleep(self, st):
        self._send(self.MISC, 0x18000000 | ((st["seconds"] << 8 | 0xFF) if st["sleep"] else 0))

    def hold_awake(self):
        self._send(self.MISC, 0x18000000)

    def light(self, on):
        self._send(self.LIGHT, 0xE007F001 if on else 0xE0003001)

    def show(self, colors, step=0):
        """Write only the zones that changed by more than `step`."""
        for z, c in enumerate(colors):
            c = tuple(max(0, min(255, round(v))) for v in c)
            old = self.last[z]
            if old is None or max(abs(a - b) for a, b in zip(c, old)) > step or (c != old and c == (0, 0, 0)):
                self._send(self.LIGHT, (0xF0 + z) << 24 | c[2] << 16 | c[0] << 8 | c[1])
                self.last[z] = c

    def forget(self):
        self.last = [None] * 3


# ======================================================================= Claude signals
def signal_colors(eff, t, s):
    """The same effect as the ceiling, for three zones (or one swell if the keyboard is a single zone)."""
    color = getattr(eff, "laptop_color", None) or s["colors"].get(eff.name, eff.color)
    if s["zones"] == 1:
        import desk_led
        levels = [desk_led.level(eff, t)] * 3
    else:  # a zone is wide: it shines while the wave is anywhere inside it
        middle = max(eff.intensity(t, p) for p in (0.02, 0.1, 0.2, 0.3))
        sides = max(eff.intensity(t, p) for p in (0.4, 0.5, 0.6, 0.7, 0.8, 0.9))
        levels = [sides, middle, sides]
    return [[round(c * max(0.0, min(1.0, v)) ** s["gamma"]) for c in color] for v in levels]


class Signals:
    """Used by daemon.py. Only sends small local messages, so it can never hold up the other lights."""

    def __init__(self, cfg):
        self.s, self.sent, self.active = settings(cfg), 0.0, False

    def configure(self, cfg):
        self.s = settings(cfg)

    def wake(self):
        if self.s["enabled"] and not running():
            start()

    def show(self, eff, t):
        if not self.s["enabled"]:
            return self.end()
        now = time.time()
        if now - self.sent >= 1.0 / self.s["fps"] - 0.004:
            self.sent, self.active = now, True
            tell({"cmd": "signal", "colors": signal_colors(eff, t, self.s)})

    def end(self):
        if self.active:
            self.active = False
            tell({"cmd": "end"})


# ======================================================================= the engine
def running():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind(ADDR)
        return False
    except OSError:
        return True
    finally:
        s.close()


def tell(msg):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.sendto(json.dumps(msg).encode(), ADDR)
    except OSError:
        pass
    finally:
        s.close()


def start():
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    subprocess.Popen([pyw if os.path.exists(pyw) else sys.executable, os.path.abspath(__file__), "engine"],
                     creationflags=0x00000008 | 0x00000200 | 0x08000000, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def demo(kind):
    """Zone test: left red, middle green, right blue. Wake test: waits until the light sleeps, then shows red."""
    colors = [[255, 0, 0], [0, 255, 0], [0, 0, 255]]
    if kind == "wake":
        st = Board().stored()
        time.sleep(st["seconds"] + 8 if st["sleep"] else 3)
        colors = [[255, 0, 0]] * 3
    else:
        time.sleep(3)
    if not running():
        start()
        time.sleep(0.6)
    end = time.time() + 8
    while time.time() < end:
        tell({"cmd": "signal", "colors": colors})
        time.sleep(0.2)
    tell({"cmd": "end"})


def refresh():
    """Settings changed: let a running engine pick them up, or start one if an effect is switched on."""
    if running():
        tell({"cmd": "reload"})
    elif (settings() or DEFAULTS)["ambient"]["on"]:
        start()


class Engine:
    def __init__(self, sock):
        self.sock, self.board, self.render = sock, Board(), Renderer()
        self.s = settings() or dict(DEFAULTS)
        self.stored = self.board.stored()
        self.overlay, self.overlay_at = None, 0.0
        self.sig = 0.0      # 0 = the keyboard's own look, 1 = Claude signal
        self.amb = 0.0      # 0 = stored colour, 1 = effect
        self.awake = 1.0    # fades to 0 when the sleep time has passed while an effect runs
        self.effect = self.s["ambient"]["effect"]
        self.swap = 1.0     # cross-fade between two effects
        self.before = None
        self.quit = False
        self.held = False

    def messages(self):
        while True:
            try:
                m = json.loads(self.sock.recv(8192))
            except BlockingIOError:
                return
            except (OSError, ValueError):
                continue
            cmd = m.get("cmd")
            if cmd == "signal":
                self.overlay, self.overlay_at = m["colors"], time.time()
            elif cmd == "end":
                self.overlay_at = 0.0
            elif cmd == "reload":
                self.s = settings() or self.s
                self.stored, self.held = self.board.stored(), False
            elif cmd == "quit":
                self.quit = True

    def own_look(self, t, dt):
        amb = self.s["ambient"]
        on = amb["on"] and not self.quit
        self.amb = min(1.0, self.amb + dt / 0.8) if on else max(0.0, self.amb - dt / 0.8)
        if amb["effect"] != self.effect and amb["effect"] in EFFECTS:
            self.before, self.effect, self.swap = self.effect, amb["effect"], 0.0
        self.swap = min(1.0, self.swap + dt / 0.8)
        base = [scale(c, 1.0 if self.stored["lit"] else 0.0) for c in self.stored["colors"]]
        if self.amb <= 0:
            self.awake = 1.0
            return base
        z = self.s["zones"]
        look = self.render.frame(self.effect, self.s["effects"], t, z)
        if self.swap < 1 and self.before:
            old = self.render.frame(self.before, self.s["effects"], t, z)
            look = [mix(a, b, ease(self.swap)) for a, b in zip(old, look)]
        # while an effect runs the engine does the sleeping itself: softly, and any keyboard or mouse wakes it
        sleepy = self.stored["sleep"] and self.render.sensors.idle() > self.stored["seconds"]
        self.awake = max(0.0, self.awake - dt / 1.5) if sleepy else min(1.0, self.awake + dt / 0.4)
        look = [scale(c, ease(self.awake)) for c in look]
        return [mix(a, b, ease(self.amb)) for a, b in zip(base, look)]

    def run(self):
        t0 = before = time.time()
        checked = full = 0.0
        idle_since, grace = None, 10.0  # the first signal may come late, while the other lights connect
        while True:
            now = time.time()
            if now - before > 5:  # the computer was asleep: the keyboard may have forgotten everything
                self.held = False
                self.board.forget()
            dt, before = min(0.3, now - before), now
            self.messages()
            if now - checked > 1.0:  # colour or sleep time changed in Control Center
                fresh, checked = self.board.stored(), now
                if fresh != self.stored:
                    self.stored, self.held = fresh, False
                    self.board.forget()
            live = self.overlay is not None and now - self.overlay_at < 1.0 and not self.quit
            self.sig = min(1.0, self.sig + dt / 0.25) if live else max(0.0, self.sig - dt / 0.7)
            look = self.own_look(now - t0, dt)
            if self.sig > 0 and self.overlay:
                look = [mix(a, b, ease(self.sig)) for a, b in zip(look, self.overlay)]
            busy = self.sig > 0 or self.amb > 0 or (self.s["ambient"]["on"] and not self.quit)
            if busy:
                idle_since, grace = None, 1.0
                if not self.held:
                    if self.s["wake"] or self.amb > 0:
                        self.board.hold_awake()
                        self.board.light(True)
                    self.held = True
                if now - full > 30:
                    self.board.forget()
                    full = now
                # slow effects do not need every tiny step; signals do
                self.board.show(look, 0 if self.sig > 0 or self.awake < 1 else 2)
            else:
                idle_since = idle_since or now
                if now - idle_since > grace or self.quit:
                    break
            fps = max(4, min(15, self.s["fps"]))
            time.sleep(max(0.005, 1.0 / fps - (time.time() - now)))

    def close(self):
        """Exactly what Control Center has stored: its colours, its sleep timer, on or off."""
        st = self.board.stored()
        self.board.forget()
        self.board.show(st["colors"])
        self.board.arm_sleep(st)
        if not st["lit"]:
            self.board.light(False)


def engine():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(ADDR)
    except OSError:
        return
    sock.setblocking(False)
    e = None
    try:
        e = Engine(sock)
        e.run()
    except Exception as x:
        log(f"ERROR {x!r}")
    finally:
        if e:
            e.close()
        sock.close()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "engine":
        engine()
    elif cmd == "info":
        print(json.dumps({**Board().stored(), "engine": running()}))
    elif cmd == "sleep" and len(sys.argv) > 2:
        b = Board()
        b.store_sleep(sys.argv[2] == "on", sys.argv[3] if len(sys.argv) > 3 else b.stored()["seconds"])
        refresh()
        print(json.dumps(b.stored()))
    elif cmd == "stop":
        tell({"cmd": "quit"})
    else:
        print(__doc__)
