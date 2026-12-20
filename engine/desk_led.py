"""Desk LED (iStrip+ Bluetooth strip, one colour at a time) as a third light.

desk_led.exe holds the Bluetooth connection; this file decides what it shows. It runs in its
own thread with its own clock, so connecting never delays the ceiling strip or the keyboard.

  python engine/desk_led.py build     # rebuild desk_led.exe from desk_led.cs (uses the compiler built into Windows)
  python engine/desk_led.py state     # connected | searching | absent | paused | idle | off
  python engine/desk_led.py release   # give the LED to the phone now
"""
import glob
import os
import socket
import subprocess
import sys
import threading
import time

from common import LOG_PATH

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(HERE, "desk_led.exe")
ADDR = ("127.0.0.1", 47824)
NO_WINDOW = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
DEFAULTS = {"enabled": False, "address": "", "fps": 25, "gamma": 1.8, "brightness": 1.0,
            "rest_on": True, "rest_color": [255, 214, 170], "rest_brightness": 1.0,
            "hold_minutes": 10, "late_release_minutes": 30,
            "dim_by": "brightness",  # or "color": scale the colour values instead
            "breath": {"wait": 4.0, "wait_urgent": 2.0, "wait_late": 6.0},  # seconds per breath
            "breath_min": 0.22,
            "colors": {}}  # effect -> colour for this LED only (its green is strong, so orange looks yellow)
MAX_LATE = 8.0  # a one-shot signal older than this is not worth showing any more


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def settings(cfg):
    s = {**DEFAULTS, **cfg.get("desk", {})}
    s["enabled"] = bool(s["enabled"] and s["address"])  # nothing to connect to without an address
    return s


def rest_rgb(s):
    if not s["rest_on"]:
        return (0, 0, 0)
    return tuple(max(0, min(255, round(c * s["rest_brightness"]))) for c in s["rest_color"])


def breath(t, period, low):
    """Breathe in, a short pause, then a longer breath out."""
    x = (t / period) % 1.0
    v = ease(x / 0.40) if x < 0.48 else 1 - ease((x - 0.48) / 0.52)
    return low + (1 - low) * v


def output(rgb, dim_by):
    """(r, g, b, brightness 0-100) for the LED. By brightness, the hue stays put and only the light level moves."""
    top = max(rgb)
    if top < 0.5:
        return (0, 0, 0, 100)
    if dim_by != "brightness":
        return (*(round(c) for c in rgb), 100)
    return (*(round(c * 255 / top) for c in rgb), max(1, round(top / 2.55)))


def level(eff, t, s=DEFAULTS):
    """Brightness 0..1 of the whole strip. It cannot show a travelling wave, so every wave
    becomes one swell: up quickly, down slowly, like a drop landing."""
    e = eff.e
    if e["kind"] == "solid":
        return eff.intensity(t, 0)
    if eff.name in s["breath"]:
        return breath(t, s["breath"][eff.name], s["breath_min"])
    if e["kind"] == "ripple":
        return eff.intensity(t, 0.15)
    waves, gap = e.get("waves", 1), e.get("gap", 0.6)
    rise = min(0.25, gap * 0.4)
    v = 0.0
    for k in range(waves):
        tau = t - k * gap
        if tau <= 0:
            continue
        fall = max(0.5, gap * 0.9) * (1.5 if k == waves - 1 else 1.0)
        v = max(v, ease(tau / rise) * (1 - ease((tau - rise) / fall)))
    return v * (1 - ease((t - (eff.duration - 0.3)) / 0.3))


def mix(a, b, w):
    return tuple(x + (y - x) * w for x, y in zip(a, b))


def ask(message, timeout=0.4):
    """Send one message to a running helper; None if there is none."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(message.encode(), ADDR)
        return s.recv(64).decode()
    except OSError:
        return None
    finally:
        s.close()


def state():
    return ask("Q") or "off"


def release(cfg, pause=180):
    """Back to the rest colour and off the air, so the phone app can connect."""
    r, g, b = rest_rgb(settings(cfg))
    return ask(f"X {r} {g} {b} {pause}")


class Desk(threading.Thread):
    def __init__(self, cfg, log):
        super().__init__(daemon=True)
        self.log = log
        self.s = settings(cfg)
        self.lock = threading.Lock()
        self.target = None      # what the other lights are showing: (Effect, start)
        self.playing = None     # what this LED is showing: (Effect, start)
        self.pending = None     # one-shot waiting for the connection: (Effect, asked at)
        self.wake_until = 0.0
        self.let_go = False
        self.link = "idle"
        self.weight = 0.0       # 0 = rest colour, 1 = effect
        self.closing = False
        self.spawned = 0.0
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setblocking(False)

    # ---------------------------------------------------- called by the engine
    def configure(self, cfg):
        with self.lock:
            self.s = settings(cfg)

    def wake(self):
        """A signal is coming: start connecting while the other lights get ready."""
        with self.lock:
            self.wake_until = time.time() + 6

    def show(self, eff, start, let_go=False):
        """let_go: nothing more to say for now, so free the LED for the phone as well."""
        with self.lock:
            self.let_go = let_go
            if eff is None:
                if self.playing and self.playing[0].duration is None:
                    self.playing = None
                self.target = None
                return
            if self.target and self.target[0] is eff:
                return
            self.target = (eff, start)
            self.pending = None
            if eff.duration and self.link != "connected":
                self.pending = (eff, time.time())
                self.playing = None
            else:
                self.playing = (eff, start)

    def clear(self):
        with self.lock:
            self.target = self.playing = self.pending = None
            self.wake_until = 0.0

    def busy(self):
        with self.lock:
            if not self.s["enabled"]:
                return False
            return bool(self.playing or self.pending or self.weight > 0)

    def close(self):
        self.closing = True
        self.join(2)

    # ---------------------------------------------------- thread
    def _spawn(self):
        if time.time() - self.spawned < 2:
            return
        self.spawned = time.time()
        if not os.path.exists(EXE):
            self.log("desk: desk_led.exe is missing, run: python engine/desk_led.py build")
            self.s["enabled"] = False
            return
        subprocess.Popen([EXE, self.s["address"], LOG_PATH], creationflags=NO_WINDOW, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _talk(self, message):
        try:
            self.sock.sendto(message.encode(), ADDR)
        except OSError:
            pass
        while True:
            try:
                self.link = self.sock.recv(64).decode()
            except BlockingIOError:
                break
            except OSError:  # nobody is listening there
                self.link = "off"
                break

    def _forget(self):
        """Nobody is talking to the helper now, so whatever it last said is out of date."""
        try:
            while True:
                self.sock.recv(64)
        except OSError:
            self.link = "idle"

    def _tick(self, dt):
        now = time.time()
        with self.lock:
            s = self.s
            if not s["enabled"]:
                self.playing = self.pending = None
                self.weight = 0.0
                if self.sent_any:
                    self._talk("R %d %d %d 0" % rest_rgb(s))
                    self.sent_any = False
                return
            if self.pending:
                if self.link == "connected":
                    self.playing, self.pending = (self.pending[0], now), None
                elif now - self.pending[1] > MAX_LATE:
                    self.pending = None
            if self.playing and self.playing[0].duration and now - self.playing[1] >= self.playing[0].duration:
                self.playing = None
            playing, pending = self.playing, self.pending
            need = playing or pending or now < self.wake_until
            rest, hold = rest_rgb(s), 0 if self.let_go else int(s["hold_minutes"] * 60)
            if self.link != "connected":
                self.weight = 0.0
            elif playing:
                self.weight = min(1.0, self.weight + dt / 0.35)
            else:
                self.weight = max(0.0, self.weight - dt / 1.2)
            w = ease(self.weight)
        tail = "%d %d %d %d" % (*rest, hold)
        if not need and w <= 0:
            if self.sent_any:
                self._talk("R " + tail)
                self.sent_any = False
            self._forget()
            return
        if self.link == "off":
            self._spawn()
        if playing:
            eff, start = playing
            v = min(1.0, max(0.0, level(eff, now - start, s))) ** s["gamma"] * s["brightness"]
            self.last = tuple(c * v for c in getattr(eff, "desk_color", None) or s["colors"].get(eff.name, eff.color))
        if self.link == "connected" and w > 0:
            self._talk("F %d %d %d %d %s" % (*output(mix(rest, self.last, w), s["dim_by"]), tail))
        else:
            self._talk("W " + tail)
        self.sent_any = True

    def run(self):
        self.last, self.sent_any = (0, 0, 0), False
        before = time.time()
        while not self.closing:
            t0 = time.time()
            try:
                self._tick(min(0.1, t0 - before))
            except Exception as e:
                self.log(f"desk ERROR {e!r}")
                time.sleep(1)
            before = t0
            time.sleep(max(0.0, 1.0 / self.s["fps"] - (time.time() - t0)))
        if self.sent_any:
            self._talk("R %d %d %d %d" % (*rest_rgb(self.s), int(self.s["hold_minutes"] * 60)))


def build():
    root = os.environ["WINDIR"]
    fw = rf"{root}\Microsoft.NET\Framework64\v4.0.30319"
    gac = rf"{root}\Microsoft.NET\assembly\GAC_MSIL"
    refs = [rf"{root}\System32\WinMetadata\Windows.{n}.winmd" for n in ("Devices", "Foundation", "Storage")]
    refs.append(rf"{fw}\System.Runtime.WindowsRuntime.dll")
    for name in ("System.Runtime", "System.Runtime.InteropServices.WindowsRuntime"):
        refs += glob.glob(rf"{gac}\{name}\*\*.dll")
    return subprocess.call([rf"{fw}\csc.exe", "/nologo", "/target:winexe", "/optimize", f"/out:{EXE}",
                            *[f"/r:{r}" for r in refs], os.path.join(HERE, "desk_led.cs")])


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "build":
        sys.exit(build())
    elif cmd == "state":
        print(state())
    elif cmd == "release":
        sys.path.insert(0, HERE)
        from common import CONFIG_PATH, load_json
        print(release(load_json(CONFIG_PATH, {})) or "off")
    else:
        print(__doc__)
