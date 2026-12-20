"""Claude Code -> fluid light effects on every connected light.

One background process owns the lights while something is showing and draws the same effect on all of
them, frame by frame. When nothing is left to show it puts every light back as it was, and exits.
Built in here: a Govee strip (strip.py), a Razer keyboard (razer_keyboard.py), an iStrip+ Bluetooth strip
(desk_led.py) and a Clevo laptop keyboard (laptop_kb.py). Everything else is in lights/.
Started through glimt.py; see there for the commands.
"""
import datetime
import json
import math
import os
import socket
import subprocess
import sys
import time

import desk_led
import laptop_kb
from common import CONFIG_PATH, ROOT, load_json, log
from effects import Effect, Solid
from lights import Lights
from strip import Strip

DAEMON_ADDR = ("127.0.0.1", 47823)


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
        self.strip_ok = True
        self.kb = None
        self.kb_ok = cfg.get("keyboard", {}).get("enabled", False)
        self.last_strip = 0.0
        self.last_stream_on = 0.0
        self.desk = desk_led.Desk(cfg, log)
        self.desk.start()
        self.laptop = laptop_kb.Signals(cfg)
        self.lights = Lights(cfg)
        st = cfg.get("strip", {})
        self.nseg = st.get("points", 20)
        self.strip_fps = st.get("fps", 25)
        self.strip_gamma = st.get("gamma", 1.8)

    # ---------------------------------------------------------- devices
    def take_strip(self):
        if self.strip or not self.strip_ok or not self.cfg.get("strip", {}).get("enabled", False):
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
            self.strip_ok = False  # not again while this process runs, so the other lights stay fluid

    def take_keyboard(self):
        if self.kb or not self.kb_ok:
            return
        import razer_keyboard as rk
        try:
            self.kb = rk.Keyboard("Glimt").__enter__()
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
        if action == "tune":  # panel: live colour picking, many messages a second
            if self.current and isinstance(self.current[0], Solid):
                eff, started = self.current
                eff.update(msg)
                eff.duration = time.time() - started + Solid.KEEP
            else:
                self.current = None
                self.queue = [(Solid(msg), None)] + [q for q in self.queue if not isinstance(q[0], Solid)]
                self.desk.wake()
                self.laptop.wake()
            return
        if action == "tune_stop":
            self.queue = [q for q in self.queue if not isinstance(q[0], Solid)]
            if self.current and isinstance(self.current[0], Solid):
                self.current[0].duration = 0.001  # over now, on every light
            return
        log(f"event {action} ({session[:8] or '-'})")
        fresh = load_json(CONFIG_PATH, None)  # pick up changes saved from the panel
        if fresh:
            self.cfg = fresh
            st = fresh.get("strip", {})
            self.strip_fps = st.get("fps", self.strip_fps)
            self.strip_gamma = st.get("gamma", self.strip_gamma)
            self.desk.configure(fresh)
            self.laptop.configure(fresh)
            self.lights.configure(fresh)
        if action in ("wait", "done", "ack", "error", "preview"):
            self.desk.wake()
            self.laptop.wake()
        if action == "stop":  # panel: clear everything
            self.waiting.clear()
            self.queue.clear()
            self.current = None
            self.base = None
            self.desk.clear()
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

    def desk_rests(self, eff, now):
        """Nobody has answered for a very long time: the ceiling keeps reminding, but the desk LED
        goes back to normal and is freed for the phone. The next signal brings it back."""
        if self.current or not self.waiting or eff.name != "wait_late":
            return False
        w, limit = self.cfg["wait"], desk_led.settings(self.cfg)["late_release_minutes"]
        late_from = min(self.waiting.values()) + w["calm_seconds"] + w["urgent_minutes"] * 60
        return now - late_from >= limit * 60

    def effect_now(self, now):
        if self.current and now - self.current[1] >= self.current[0].duration:
            self.current = None
        if not self.current and self.queue:
            name, seconds = self.queue.pop(0)
            eff = name if isinstance(name, Solid) else Effect(name, self.cfg)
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
                self.desk.show(None, 0)
                self.laptop.end()
                self.lights.show(None)
                if idle_since is None:
                    idle_since = t0
                    self.release()
                if t0 - idle_since > 1.5 and not self.desk.busy() and not self.lights.busy():  # nothing more came in: done
                    break
                time.sleep(0.05)
                continue
            idle_since = None
            if self.desk_rests(eff, t0):
                self.desk.show(None, 0, let_go=True)
            else:
                self.desk.show(eff, (self.current or self.base[1:])[1])
            self.laptop.show(eff, t)
            self.lights.show(eff, (self.current or self.base[1:])[1])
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
        self.desk.close()
        self.laptop.end()
        self.lights.close()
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
            d.laptop.end()
            d.lights.close()
            d.desk.close()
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
    if msg["action"] in ("restore", "stop", "tune_stop"):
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
    subprocess.Popen([exe, os.path.join(ROOT, "glimt.py"), "daemon", json.dumps(msg)],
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
        print(sys.modules["__main__"].__doc__)
