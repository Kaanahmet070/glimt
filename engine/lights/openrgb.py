"""OpenRGB: keyboards, mice, headsets, fans, memory and mainboards of most brands, through the OpenRGB
program's SDK server. Afterwards every device gets the mode and colours it had before."""
import math
import socket
import struct

NAME = {"en": "OpenRGB devices", "tr": "OpenRGB cihazları"}
ABOUT = {"en": "Keyboards, mice, fans and more from Corsair, Logitech, ASUS, MSI and others",
         "tr": "Corsair, Logitech, ASUS, MSI ve diğerlerinin klavye, fare, fan gibi cihazları"}
HELP = {"en": "Install OpenRGB and press Start Server on its SDK Server tab.",
        "tr": "OpenRGB'yi kur, SDK Server sekmesinde Start Server'a bas."}
FIELDS = [
    {"key": "only", "type": "text", "label": {"en": "Only devices named", "tr": "Yalnızca adı şu olanlar"},
     "example": "Corsair, K70", "hint": {"en": "Empty = all of them", "tr": "Boş = hepsi"}},
    {"key": "host", "type": "text", "label": {"en": "Address", "tr": "Adres"}, "default": "127.0.0.1"},
    {"key": "port", "type": "number", "label": {"en": "Port", "tr": "Port"}, "default": 6742},
]
COUNT, DATA, VERSION, CLIENT, UPDATE_LEDS, CUSTOM_MODE, UPDATE_MODE = 0, 1, 40, 50, 1050, 1100, 1101


class Reader:
    def __init__(self, data):
        self.d, self.at = data, 0

    def take(self, fmt):
        v = struct.unpack_from("<" + fmt, self.d, self.at)
        self.at += struct.calcsize("<" + fmt)
        return v if len(v) > 1 else v[0]

    def text(self):
        n = self.take("H")
        self.at += n
        return self.d[self.at - n:self.at].split(b"\0")[0].decode("utf-8", "replace")

    def colors(self):
        return [self.take("4B")[:3] for _ in range(self.take("H"))]


def parse(data):
    """One device description, protocol version 1."""
    r = Reader(data)
    r.take("I")  # size
    r.take("i")  # type
    name, vendor, *_ = [r.text() for _ in range(6)]  # name, vendor, description, version, serial, location
    n_modes, active = r.take("H"), r.take("i")
    modes = []
    for _ in range(n_modes):
        start = r.at
        r.text()
        r.take("i8I")  # value, flags, speed min/max, colours min/max, speed, direction, colour mode
        r.colors()
        modes.append(data[start:r.at])
    zones = []
    for _ in range(r.take("H")):
        r.text()
        r.take("i")
        _, _, count = r.take("3I")
        grid = None
        if r.take("H"):
            h, w = r.take("2I")
            grid = [[r.take("I") for _ in range(w)] for _ in range(h)]
        zones.append((count, grid))
    for _ in range(r.take("H")):
        r.text()
        r.take("I")
    return {"name": name, "vendor": vendor, "active": active, "modes": modes, "zones": zones, "colors": r.colors()}


def places(dev):
    """Distance from the middle for every LED: in two dimensions for keyboards, along the line for the rest."""
    out = []
    for count, grid in dev["zones"]:
        at = [abs((i + 0.5) / count - 0.5) * 2 for i in range(count)] if count > 2 else [0.15] * count
        if grid and len(grid[0]) > 1:
            cy, cx = (len(grid) - 1) / 2, (len(grid[0]) - 1) / 2
            far = math.hypot(cx * 0.55, cy)
            for y, row in enumerate(grid):
                for x, led in enumerate(row):
                    if led < count:
                        at[led] = math.hypot((x - cx) * 0.55, y - cy) / far
        out += at
    n = len(dev["colors"])
    return (out + [0.5] * n)[:n]


class Light:
    fps = 25
    gamma = 1.4

    def __init__(self, settings):
        self.addr = (settings["host"], int(settings["port"]))
        self.only = [x.strip().lower() for x in settings["only"].split(",") if x.strip()]
        self.sock = None

    def _send(self, device, kind, data=b""):
        self.sock.sendall(b"ORGB" + struct.pack("<III", device, kind, len(data)) + data)

    def _get(self, n):
        out = b""
        while len(out) < n:
            part = self.sock.recv(n - len(out))
            if not part:
                raise ConnectionError("OpenRGB closed the connection")
            out += part
        return out

    def _ask(self, device, kind, data=b""):
        self._send(device, kind, data)
        while True:
            head = self._get(16)
            got, size = struct.unpack("<4xI", head[4:12])[0], struct.unpack("<I", head[12:])[0]
            body = self._get(size)
            if got == kind:  # skip notices such as "the device list changed"
                return body

    def open(self):
        self.sock = socket.create_connection(self.addr, timeout=4)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._ask(0, VERSION, struct.pack("<I", 1))
        self._send(0, CLIENT, b"Glimt\0")
        self.devices, self.positions = [], []
        for i in range(struct.unpack("<I", self._ask(0, COUNT))[0]):
            dev = parse(self._ask(i, DATA, struct.pack("<I", 1)))
            label = f"{dev['vendor']} {dev['name']}".lower()
            if dev["colors"] and (not self.only or any(x in label for x in self.only)):
                dev["index"] = i
                self.devices.append(dev)
                self.positions += places(dev)
        if not self.devices:
            raise LookupError("OpenRGB has no matching device")
        for dev in self.devices:
            self._send(dev["index"], CUSTOM_MODE)

    def _colors(self, dev, colors):
        body = struct.pack("<H", len(colors)) + b"".join(bytes(c) + b"\0" for c in colors)
        self._send(dev["index"], UPDATE_LEDS, struct.pack("<I", len(body) + 4) + body)

    def show(self, colors):
        at = 0
        for dev in self.devices:
            n = len(dev["colors"])
            self._colors(dev, colors[at:at + n])
            at += n

    def close(self):
        if not self.sock:
            return
        try:
            for dev in getattr(self, "devices", []):
                self._colors(dev, dev["colors"])
                if 0 <= dev["active"] < len(dev["modes"]):
                    mode = dev["modes"][dev["active"]]
                    self._send(dev["index"], UPDATE_MODE, struct.pack("<Ii", len(mode) + 8, dev["active"]) + mode)
        finally:
            self.sock.close()
            self.sock = None
