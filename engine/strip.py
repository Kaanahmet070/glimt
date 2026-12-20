"""A Govee RGBIC strip on the local network (LAN Control), no cloud account involved."""
import base64
import json
import socket
import time

from common import DEVICE_PATH, load_json, log, save_json

SCAN_ADDR = ("239.255.255.250", 4001)
LISTEN_PORT = 4002
CMD_PORT = 4003


def local_ip(towards):
    """Our address on the network that leads there. Nothing is sent."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((towards or "8.8.8.8", 1))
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
    ip = local_ip(load_json(DEVICE_PATH, {}).get("ip") or cfg.get("ip"))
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
