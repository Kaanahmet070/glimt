"""Claude Code -> fluid light effects on a Govee RGBIC strip (LAN) and a Razer keyboard (Chroma SDK).

One background "light daemon" owns both devices while something is showing and draws
the same effect on both, frame by frame. When nothing is left to show it puts the strip
back exactly as it was, hands the keyboard back to Synapse, and exits.

Usage:
  python govee_signal.py hook             # Claude Code hooks (hook JSON on stdin)
  python govee_signal.py send <action>    # done | ack | error | wait | restore  (from any script)
  python govee_signal.py demo             # play every effect once (about 40 s)
  python govee_signal.py status           # print the strip's current state
"""
import base64
import datetime
import json
import math
import os
import shutil
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CONFIG_PATH = os.path.join(HERE, "config.json")
EXAMPLE_PATH = os.path.join(HERE, "config.example.json")
DEVICE_PATH = os.path.join(HERE, "device.json")
LOG_PATH = os.path.join(HERE, "govee.log")

SCAN_ADDR = ("239.255.255.250", 4001)
LISTEN_PORT = 4002
CMD_PORT = 4003
DAEMON_ADDR = ("127.0.0.1", 47823)


def log(msg):
    try:
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > 200_000:
            os.replace(LOG_PATH, LOG_PATH + ".old")
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
    except OSError:
        pass


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


if not os.path.exists(CONFIG_PATH) and os.path.exists(EXAMPLE_PATH):
    shutil.copyfile(EXAMPLE_PATH, CONFIG_PATH)  # first run: start from the example settings


# ======================================================================= Govee strip

def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.1.1", 1))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def listener(timeout):
    r = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    r.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    r.bind(("", LISTEN_PORT))
    r.settimeout(timeout)
    return r


def scan(cfg, seconds=4):
    want_sku = cfg.get("sku")
    r = listener(0.8)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
    ip = local_ip()
    if ip:
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
    msg = json.dumps({"msg": {"cmd": "scan", "data": {"account_topic": "reserve"}}}).encode()
    end = time.time() + seconds
    try:
        while time.time() < end:
            s.sendto(msg, SCAN_ADDR)
            try:
                data, _ = r.recvfrom(4096)
            except socket.timeout:
                continue
            d = json.loads(data).get("msg", {}).get("data", {})
            if d.get("ip") and (not want_sku or d.get("sku") == want_sku):
                log(f"scan found {d.get('sku')} at {d['ip']}")
                return d["ip"]
    finally:
        r.close()
        s.close()
    return None


def _ble_packet(body):
    body = body + [0] * (19 - len(body))
    x = 0
    for v in body:
        x ^= v
    return base64.b64encode(bytes(body + [x])).decode()


class Strip:
    def __init__(self, cfg):
        self.cfg = cfg
        self.ip = load_json(DEVICE_PATH, {}).get("ip") or cfg.get("ip")
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.last_frame = None

    def _send(self, cmd, data):
        self.sock.sendto(json.dumps({"msg": {"cmd": cmd, "data": data}}).encode(), (self.ip, CMD_PORT))

    def status(self):
        for attempt in range(2):
            if self.ip:
                r = listener(1.0)
                try:
                    for _ in range(3):
                        try:
                            self._send("devStatus", {})
                            data, _ = r.recvfrom(4096)
                            d = json.loads(data)["msg"]
                            if d.get("cmd") == "devStatus":
                                return d["data"]
                        except (socket.timeout, OSError, ValueError, KeyError):
                            pass
                finally:
                    r.close()
            if attempt == 0:
                new_ip = scan(self.cfg)
                if not new_ip:
                    break
                self.ip = new_ip
                save_json(DEVICE_PATH, {"ip": new_ip})
        raise RuntimeError("LED strip not reachable (is LAN Control on?)")

    def on(self, value=True):
        self._send("turn", {"value": 1 if value else 0})

    def brightness(self, value):
        self._send("brightness", {"value": max(1, min(100, int(value)))})

    def color(self, rgb):
        r, g, b = rgb
        self._send("colorwc", {"color": {"r": r, "g": g, "b": b}, "colorTemInKelvin": 0})

    def kelvin(self, k):
        self._send("colorwc", {"color": {"r": 0, "g": 0, "b": 0}, "colorTemInKelvin": int(k)})

    def segments(self, colors):
        """One colour per segment, all in a single UDP message (segments with the same colour share a packet)."""
        if colors == self.last_frame:
            return 0
        prev = self.last_frame or [None] * len(colors)
        groups = {}
        for i, c in enumerate(colors):
            if c != prev[i]:  # only segments that changed since the last frame
                groups[c] = groups.get(c, 0) | (1 << i)
        packets = [_ble_packet([0x33, 0x05, 0x15, 0x01, r, g, b, 0, 0, 0, 0, 0, m & 0xFF, (m >> 8) & 0xFF])
                   for (r, g, b), m in groups.items()]
        self._send("ptReal", {"command": packets})
        self.last_frame = colors
        return len(packets)

    # --- real-time streaming mode (the one Govee Desktop / Razer sync use): smooth, the strip
    #     blends between the points we send.
    def _razer(self, body):
        x = 0
        for v in body:
            x ^= v
        self._send("razer", {"pt": base64.b64encode(bytes(body + [x])).decode()})

    def stream_on(self):
        self._razer([0xBB, 0x00, 0x01, 0xB1, 0x01])

    def stream_off(self):
        self._razer([0xBB, 0x00, 0x01, 0xB1, 0x00])

    def stream_frame(self, colors, blend=True):
        body = [0xBB, 0x00, 2 + 3 * len(colors), 0xB0, 0x01 if blend else 0x00, len(colors)]
        for r, g, b in colors:
            body += [r, g, b]
        self._razer(body)

    def apply(self, st):
        """Put the strip back into a state read by status()."""
        if not st.get("onOff"):
            self.on(False)
            return
        self.on(True)
        time.sleep(0.1)
        k = st.get("colorTemInKelvin") or 0
        if k:
            self.kelvin(k)
        else:
            c = st.get("color", {})
            self.color((c.get("r", 255), c.get("g", 255), c.get("b", 255)))
        time.sleep(0.1)
        self.brightness(st.get("brightness", 100))


# ======================================================================= effects
# Every effect is a function (t, p) -> intensity 0..1 plus a colour, where t is seconds
# since the effect started and p is the distance from the middle (0 = centre, 1 = the ends).
# The strip and the keyboard are both drawn from the same function, so they move together.

def _gauss(x, w):
    return math.exp(-(x / w) ** 2)


def _ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


class Effect:
    def __init__(self, name, cfg):
        self.name = name
        self.e = cfg["effects"][name]
        self.color = tuple(self.e["color"])
        self.duration = self.e.get("duration")  # None = loops until stopped

    def intensity(self, t, p):
        e = self.e
        kind = e["kind"]
        if kind == "ripple":  # endless soft rings flowing out of the centre
            phase = p / e["wavelength"] - t / e["period"]
            crest = (0.5 + 0.5 * math.cos(2 * math.pi * phase)) ** e["sharpness"]
            v = e["base"] + (1 - e["base"]) * crest
            out = 1.0 if not self.duration else 1 - _ease((t - (self.duration - 0.6)) / 0.6)
            return v * e.get("max", 1.0) * _ease(t / 0.8) * out
        if kind == "bloom":  # waves open from the centre, fill the room, then fade
            v = 0.0
            for k in range(e["waves"]):
                tau = t - k * e["gap"]
                if tau <= 0:
                    continue
                front = tau * e["speed"]
                v = max(v, _gauss(p - front, e["width"]), e["fill"] * (p < front) * math.exp(-tau * 1.2))
            fade = 1 - _ease((t - (self.duration - e["fade"])) / e["fade"])
            return v * fade
        if kind == "ring":  # one soft ring travelling out (or in) and dying away
            v = 0.0
            for k in range(e.get("waves", 1)):
                tau = t - k * e.get("gap", 0.6)
                if tau <= 0:
                    continue
                front = tau * e["speed"]
                pos = 1 - front if e.get("inward") else front
                v = max(v, _gauss(p - pos, e["width"]) * math.exp(-tau * e["decay"]))
            return v * (1 - _ease((t - (self.duration - 0.4)) / 0.4))
        return 0.0

    def rgb(self, t, p, gamma, levels=0):
        v = max(0.0, min(1.0, self.intensity(t, p)))
        if levels:  # fewer distinct shades -> fewer packets for the strip
            v = round(v * levels) / levels
        v = v ** gamma
        return tuple(int(c * v) for c in self.color)


# ======================================================================= the daemon

class Daemon:
    def __init__(self, cfg, sock):
        self.cfg = cfg
        self.sock = sock
        self.waiting = {}          # session -> start time
        self.queue = []            # one-shot effects waiting to play
        self.current = None        # (Effect, start) of the playing one-shot
        self.base = None           # (stage name, Effect, start) of the wait loop
        self.strip = None
        self.strip_orig = None
        self.kb = None
        self.kb_ok = cfg.get("keyboard", {}).get("enabled", False)
        self.last_strip = 0.0
        self.last_stream_on = 0.0
        st = cfg.get("strip", {})
        self.nseg = st.get("points", 20)
        self.strip_fps = st.get("fps", 25)
        self.strip_gamma = st.get("gamma", 1.8)

    # ---------------------------------------------------------- devices
    def take_strip(self):
        if self.strip or not self.cfg.get("strip", {}).get("enabled", True):
            return
        try:
            s = Strip(self.cfg)
            self.strip_orig = s.status()
            s.on(True)
            time.sleep(0.4 if not self.strip_orig.get("onOff") else 0.1)  # let it power up
            s.brightness(100)
            time.sleep(0.1)
            s.stream_on()
            time.sleep(0.15)
            self.strip = s
            self.last_stream_on = time.time()
        except Exception as e:
            log(f"strip unavailable: {e!r}")
            self.cfg.setdefault("strip", {})["enabled"] = False

    def take_keyboard(self):
        if self.kb or not self.kb_ok:
            return
        import razer_keyboard as rk
        try:
            self.kb = rk.Keyboard("Claude Signals").__enter__()
        except Exception as e:
            log(f"keyboard unavailable: {e!r}")
            self.kb = None
            self.kb_fail = getattr(self, "kb_fail", 0) + 1
            if self.kb_fail > 5:
                self.kb_ok = False

    def ready(self):
        self.take_strip()
        self.take_keyboard()
        return time.time()

    def release(self):
        if self.kb:
            self.kb.__exit__(None, None, None)
            self.kb = None
        if self.strip and self.strip_orig:
            self.strip.stream_off()
            time.sleep(0.4)  # let the last effect frames land first, or they switch it back on
            want_on = bool(self.strip_orig.get("onOff"))
            for _ in range(3):
                self.strip.apply(self.strip_orig)
                time.sleep(0.5)
                try:
                    if bool(self.strip.status().get("onOff")) == want_on:
                        break
                except Exception:
                    break
        self.strip = None

    # ---------------------------------------------------------- messages
    def handle(self, msg):
        action, session = msg.get("action"), msg.get("session", "")
        log(f"event {action} ({session[:8] or '-'})")
        fresh = load_json(CONFIG_PATH, None)  # pick up changes saved from the panel
        if fresh:
            fresh.setdefault("strip", {})["enabled"] = self.cfg.get("strip", {}).get("enabled", True) and \
                fresh.get("strip", {}).get("enabled", True)
            self.cfg = fresh
            st = fresh.get("strip", {})
            self.strip_fps = st.get("fps", self.strip_fps)
            self.strip_gamma = st.get("gamma", self.strip_gamma)
        if action == "stop":  # panel: clear everything
            self.waiting.clear()
            self.queue.clear()
            self.current = None
            self.base = None
        elif action == "preview":  # panel: play any effect for a while
            name = msg.get("effect")
            if name in self.cfg["effects"]:
                self.queue = [(name, float(msg.get("seconds", 6)))]
                self.current = None
        elif action == "wait":
            self.waiting.setdefault(session, time.time())
        elif action == "restore":
            self.waiting.pop(session, None)
        elif action in ("done", "ack", "error"):
            if action == "ack":
                self.waiting.pop(session, None)  # the user answered this session
            if action in self.cfg["effects"] and self.cfg["effects"][action].get("enabled", True):
                self.queue.append((action, None))

    def drain(self):
        while True:
            try:
                data, _ = self.sock.recvfrom(4096)
                self.handle(json.loads(data))
            except BlockingIOError:
                return
            except (OSError, ValueError):
                return

    # ---------------------------------------------------------- what to show
    def wait_stage(self, now):
        oldest = min(self.waiting.values())
        w = self.cfg["wait"]
        elapsed = now - oldest
        if elapsed >= w["calm_seconds"] + w["urgent_minutes"] * 60:
            return "wait_late"
        if elapsed >= w["calm_seconds"]:
            return "wait_urgent"
        return "wait"

    def effect_now(self, now):
        if self.current and now - self.current[1] >= self.current[0].duration:
            self.current = None
        if not self.current and self.queue:
            name, seconds = self.queue.pop(0)
            eff = Effect(name, self.cfg)
            if seconds:
                eff.duration = seconds
            now = self.ready()  # start the clock only once the devices can show it
            self.current = (eff, now)
            self.base = None  # the wait loop fades back in afterwards
        if self.current:
            return self.current[0], now - self.current[1]
        if self.waiting:
            stage = self.wait_stage(now)
            if not self.base or self.base[0] != stage:
                now = self.ready()
                self.base = (stage, Effect(stage, self.cfg), now)
            return self.base[1], now - self.base[2]
        return None, 0

    # ---------------------------------------------------------- loop
    def run(self):
        frame = 1.0 / self.cfg.get("keyboard", {}).get("fps", 25)
        kb_pos = kb_positions()
        seg_pos = [abs((i + 0.5) / self.nseg - 0.5) * 2 for i in range(self.nseg)]
        start = time.time()
        idle_since = None
        while time.time() - start < 8 * 3600:
            t0 = time.time()
            self.drain()
            eff, t = self.effect_now(t0)
            if eff is None:
                if idle_since is None:
                    idle_since = t0
                    self.release()
                if t0 - idle_since > 1.5:  # nothing more came in: done
                    break
                time.sleep(0.05)
                continue
            idle_since = None
            self.take_strip()
            self.take_keyboard()
            if self.kb:
                try:
                    grid = [[eff.rgb(t, p, 1.0) for p in row] for row in kb_pos]
                    self.kb.custom(grid)
                except Exception as e:
                    log(f"keyboard dropped: {e.__class__.__name__}, reconnecting")
                    self.kb = None
            if self.strip and t0 - self.last_strip >= 1.0 / self.strip_fps:
                if t0 - self.last_stream_on >= 5.0:  # re-arm streaming now and then, in case it dropped out
                    self.strip.stream_on()
                    self.last_stream_on = t0
                self.strip.stream_frame([eff.rgb(t, p, self.strip_gamma) for p in seg_pos])
                self.last_strip = t0
            time.sleep(max(0.0, frame - (time.time() - t0)))
        self.release()


def kb_positions(rows=6, cols=22):
    cy, cx = (rows - 1) / 2, (cols - 1) / 2
    far = math.hypot(cx * 0.55, cy)
    return [[math.hypot((x - cx) * 0.55, y - cy) / far for x in range(cols)] for y in range(rows)]


def in_quiet_hours(cfg):
    q = cfg.get("quiet_hours", {})
    if not q.get("enabled"):
        return False
    now = datetime.datetime.now().strftime("%H:%M")
    start, end = q.get("start", "00:00"), q.get("end", "08:00")
    return start <= now < end if start <= end else (now >= start or now < end)


def daemon_main(first_msgs):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(DAEMON_ADDR)
    except OSError:  # one is already running: give it our messages
        for m in first_msgs:
            send(m)
        return
    sock.setblocking(False)
    cfg = load_json(CONFIG_PATH, {})
    d = Daemon(cfg, sock)
    for m in first_msgs:
        d.handle(m)
    try:
        d.run()
    except Exception as e:
        log(f"daemon ERROR {e!r}")
        try:
            d.release()
        except Exception:
            pass
    finally:
        sock.close()


# ======================================================================= entry points

def daemon_running():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind(DAEMON_ADDR)
        return False
    except OSError:
        return True
    finally:
        s.close()


def send(msg):
    socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(json.dumps(msg).encode(), DAEMON_ADDR)


def deliver(msg):
    """Give an event to the running daemon, or start one for it."""
    if msg["action"] in ("restore", "stop"):
        if daemon_running():
            send(msg)
        return  # nothing is showing, nothing to restore
    if in_quiet_hours(load_json(CONFIG_PATH, {})):
        return
    if daemon_running():
        send(msg)
        return
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    exe = pyw if os.path.exists(pyw) else sys.executable
    flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
    subprocess.Popen([exe, os.path.abspath(__file__), "daemon", json.dumps(msg)],
                     creationflags=flags, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def action_for_hook(ev):
    name = ev.get("hook_event_name")
    if name == "Stop":
        return "done"
    if name == "StopFailure":
        return "error"
    if name == "Notification":
        kind = ev.get("notification_type", "")
        msg = (ev.get("message") or "").lower()
        if kind in ("permission_prompt", "elicitation_dialog") or (not kind and "permission" in msg):
            return "wait"
        return None
    if name == "PreToolUse" and ev.get("tool_name") == "AskUserQuestion":
        return "wait"
    if name == "UserPromptSubmit":
        return "ack"
    if name in ("PostToolUse", "PostToolUseFailure"):
        return "restore"
    return None


def hook():
    try:
        ev = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return
    action = action_for_hook(ev)
    if action:
        deliver({"action": action, "session": ev.get("session_id", "")})


def main():
    args = sys.argv[1:]
    if not args or args[0] == "hook":
        hook()
    elif args[0] == "daemon":
        daemon_main([json.loads(a) for a in args[1:]])
    elif args[0] == "preview" and len(args) > 1:
        deliver({"action": "preview", "effect": args[1], "seconds": float(args[2]) if len(args) > 2 else 6,
                 "session": "panel"})
    elif args[0] == "send" and len(args) > 1:
        deliver({"action": args[1], "session": args[2] if len(args) > 2 else "manual"})
    elif args[0] == "status":
        print(json.dumps(Strip(load_json(CONFIG_PATH, {})).status(), indent=2))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
