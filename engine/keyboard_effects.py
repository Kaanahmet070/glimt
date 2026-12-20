"""The laptop keyboard's own effects, and the live inputs some of them follow."""
import ctypes as C
import math
import random
import time
import uuid


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def mix(a, b, w):
    return tuple(x + (y - x) * w for x, y in zip(a, b))


def scale(c, v):
    return tuple(x * v for x in c)


def hsv(h, s=1.0, v=1.0):
    return tuple(255 * v * (1 - s * max(0.0, min(k, 4 - k, 1.0))) for k in ((n + h * 6) % 6 for n in (5, 3, 1)))


# ======================================================================= live inputs for some effects
class Sensors:
    """Sound level, processor load and "someone just used the computer". Reads no keys and no audio content."""

    def __init__(self):
        self.level = self.load = 0.0
        self._meter, self._meter_at, self._peak = None, 0.0, 0.2
        self._cpu, self._cpu_at = None, 0.0
        self._tick, self.hit_at = None, 0.0
        self._sound_at = 0.0

    @staticmethod
    def _call(obj, index, *args):
        vtbl = C.cast(obj, C.POINTER(C.POINTER(C.c_void_p))).contents
        types = [C.c_void_p] + [type(a) if isinstance(a, C._SimpleCData) else C.c_void_p for a in args]
        return C.WINFUNCTYPE(C.c_long, *types)(vtbl[index])(obj, *args)

    def _open_meter(self):
        guid = lambda s: (C.c_ubyte * 16)(*uuid.UUID(s).bytes_le)
        ole = C.windll.ole32
        ole.CoInitializeEx(None, 0)
        enum, dev, meter = C.c_void_p(), C.c_void_p(), C.c_void_p()
        if ole.CoCreateInstance(guid("BCDE0395-E52F-467C-8E3D-C4579291692E"), None, 1,
                                guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), C.byref(enum)):
            return None
        try:
            if self._call(enum, 4, C.c_int(0), C.c_int(1), C.byref(dev)):  # GetDefaultAudioEndpoint
                return None
            hr = self._call(dev, 3, guid("C02216F6-8C67-4B5B-9D00-D008E73E0064"), C.c_int(1), None, C.byref(meter))
            self._call(dev, 2)
            return None if hr else meter
        finally:
            self._call(enum, 2)

    def sound(self):
        """0..1, following the loudness that is playing now, adjusted to the volume in use."""
        now = time.time()
        dt, self._sound_at = min(0.5, now - self._sound_at), now
        if now - self._meter_at > 4:  # the default speaker may have changed
            if self._meter:
                self._call(self._meter, 2)
            self._meter, self._meter_at = self._open_meter(), now
        v = C.c_float()
        if not self._meter or self._call(self._meter, 3, C.byref(v)):
            v.value = 0.0
        self._peak = max(v.value, self._peak * 0.93 ** dt, 0.03)
        target = (v.value / self._peak) ** 1.6
        self.level = target if target > self.level else max(target, self.level - dt * 2.6)
        return self.level

    def cpu(self):
        now = time.time()
        if now - self._cpu_at >= 0.8:
            t = [C.c_ulonglong() for _ in range(3)]
            C.windll.kernel32.GetSystemTimes(*[C.byref(x) for x in t])
            idle, total = t[0].value, t[1].value + t[2].value
            if self._cpu and total > self._cpu[1]:
                load = 1 - (idle - self._cpu[0]) / (total - self._cpu[1])
                self.load += (max(0.0, min(1.0, load)) - self.load) * 0.35
            self._cpu, self._cpu_at = (idle, total), now
        return self.load

    def idle(self):
        """Seconds since any keyboard or mouse on this computer was used."""
        info = (C.c_uint * 2)(8, 0)
        C.windll.user32.GetLastInputInfo(C.byref(info))
        if info[1] != self._tick:
            self._tick, self.hit_at = info[1], time.time()
        return ((C.windll.kernel32.GetTickCount() - info[1]) & 0xFFFFFFFF) / 1000


# ======================================================================= effects
# f(t, z, p, s) -> (r, g, b): t seconds, z zone 0..2 (left, middle, right), p its settings, s the shared state

SIDE = (1.0, 0.0, 1.0)  # distance of each zone from the middle


def _swell(x, sharp=1.5):
    return (0.5 + 0.5 * math.cos(2 * math.pi * x)) ** sharp


def _noise(x, seed):
    """Smooth random curve, 0..1."""
    i, f = math.floor(x), ease(x - math.floor(x))
    r = lambda n: random.Random(n * 7919 + seed * 104729).random()
    return r(i) + (r(i + 1) - r(i)) * f


def breathe(t, z, p, s):
    x = t * p["speed"] / 4.5 % 1.0
    v = ease(x / 0.4) if x < 0.48 else 1 - ease((x - 0.48) / 0.52)
    return scale(p["color"], (0.06 + 0.94 * v) ** 1.6)


def wave(t, z, p, s):
    return mix(scale(p["color2"], 0.35), p["color"], _swell(SIDE[z] * 0.36 - t * p["speed"] / 2.6))


def rainbow(t, z, p, s):
    return hsv((t * p["speed"] / 14 - z * 0.16) % 1.0)


def aurora(t, z, p, s):
    x = t * p["speed"] / 5
    a, b = _noise(x + z * 0.45, 1), _noise(x * 0.7 + z * 0.6, 2)
    c = mix(mix((0, 255, 90), (0, 170, 200), a), (130, 0, 255), ease(b * 1.5 - 0.55))
    return scale(c, 0.22 + 0.78 * _noise(x * 1.3 + z * 0.8, 3))


def ocean(t, z, p, s):
    x = t * p["speed"]
    v = 0.55 * _swell(z * 0.22 - x / 6, 1) + 0.45 * _swell(z * 0.31 + x / 9.5, 1)
    return mix((0, 12, 110), (0, 210, 220), v ** 1.5)


def ember(t, z, p, s):
    x = t * p["speed"]
    v = 0.55 * _noise(x * 1.1, z + 10) + 0.45 * _noise(x * 4.2, z + 20)
    return scale(mix((255, 22, 0), (255, 105, 8), v), 0.25 + 0.75 * v)


def heartbeat(t, z, p, s):
    x = t * p["speed"] / 1.6 % 1.0 - SIDE[z] * 0.06
    beat = lambda at: ease((x - at) / 0.13) * (1 - ease((x - at - 0.13) / 0.28))
    return scale(p["color"], 0.05 + 0.95 * max(beat(0.07), 0.65 * beat(0.36)))


def rain(t, z, p, s):
    x = t * p["speed"] / 1.7 + z * 0.37
    i, f = math.floor(x), x % 1.0
    strong = random.Random(i * 31 + z * 977).random()
    v = ease(f / 0.22) * (1 - ease((f - 0.22) / 0.75)) * (0.35 + 0.65 * strong) if strong > 0.3 else 0.0
    return mix(scale(p["color2"], 0.3), p["color"], v)


def scanner(t, z, p, s):
    pos = 1 - math.cos(t * p["speed"] * 2.2)  # 0..2 and back
    return scale(p["color"], 0.03 + 0.97 * math.exp(-((z - pos) / 0.55) ** 2))


def touch(t, z, p, s):
    s.idle()
    since = time.time() - s.hit_at - SIDE[z] * 0.12
    v = math.exp(-max(0.0, since) * 1.6 * p["speed"]) if since >= 0 else 0.0
    return mix(scale(p["color2"], 0.35), p["color"], v)


def music(t, z, p, s):
    if z == 0 or not hasattr(s, "now"):
        s.now = s.sound()
    v = s.now if z == 1 else max(0.0, s.now * 1.35 - 0.35)  # quiet: middle only, loud: spreads out
    return scale(mix(p["color2"], p["color"], v), 0.05 + 0.95 * v)


def load(t, z, p, s):
    v = s.cpu() if z == 0 else s.load
    c = mix((0, 90, 255), (0, 255, 60), v / 0.35) if v < 0.35 else \
        mix((0, 255, 60), (255, 140, 0), (v - 0.35) / 0.3) if v < 0.65 else \
        mix((255, 140, 0), (255, 0, 0), min(1.0, (v - 0.65) / 0.3))
    s.phase = getattr(s, "phase", 0.0)
    if z == 0:
        s.phase += min(0.3, max(0.0, t - getattr(s, "phase_t", t))) * (0.22 + 1.0 * v)
        s.phase_t = t
    return scale(c, 0.35 + 0.65 * _swell(s.phase - SIDE[z] * 0.12, 1))


def day(t, z, p, s):
    n = time.localtime()
    h = (n.tm_hour + n.tm_min / 60 + (z - 1) * 0.7) % 24
    sky = [(0, (30, 0, 90)), (5.5, (60, 0, 110)), (7, (255, 80, 30)), (9, (255, 190, 110)), (13, (255, 225, 190)),
           (17, (255, 170, 70)), (19, (255, 60, 20)), (20.5, (150, 0, 120)), (22, (40, 0, 110)), (24, (30, 0, 90))]
    for (a, ca), (b, cb) in zip(sky, sky[1:]):
        if a <= h <= b:
            return scale(mix(ca, cb, ease((h - a) / (b - a))), 0.88 + 0.12 * _swell(t * p["speed"] / 9 - z * 0.2, 1))


EFFECTS = {  # key: (function, name, description, default settings)
    "aurora": (aurora, {"en": "Northern lights", "tr": "Kuzey ışıkları"},
               {"en": "Green, turquoise and violet slowly melt together", "tr": "Yeşil, turkuaz ve mor yavaşça birbirine akar"}, {}),
    "ocean": (ocean, {"en": "Ocean", "tr": "Okyanus"},
               {"en": "Tides from deep blue to turquoise", "tr": "Derin maviden turkuaza gelgit"}, {}),
    "ember": (ember, {"en": "Fireplace", "tr": "Şömine"},
               {"en": "Warm light that flickers like embers", "tr": "Kor gibi titreyen sıcak ışık"}, {}),
    "rainbow": (rainbow, {"en": "Rainbow", "tr": "Gökkuşağı"},
               {"en": "Every colour flows from left to right", "tr": "Bütün renkler soldan sağa akar"}, {}),
    "wave": (wave, {"en": "Water drop", "tr": "Su damlası"},
               {"en": "A wave opens from the centre", "tr": "Ortadan kenarlara açılan dalga"}, {"color": [0, 160, 255], "color2": [0, 0, 90]}),
    "breathe": (breathe, {"en": "Breath", "tr": "Nefes"},
               {"en": "One colour, calm breathing", "tr": "Tek renk, sakin nefes ritmi"}, {"color": [0, 0, 255]}),
    "heartbeat": (heartbeat, {"en": "Heartbeat", "tr": "Kalp atışı"},
               {"en": "A double pulse", "tr": "Çift vuruşlu nabız"}, {"color": [255, 0, 20]}),
    "rain": (rain, {"en": "Rain", "tr": "Yağmur"},
               {"en": "Drops falling at random", "tr": "Rastgele düşen damlalar"}, {"color": [90, 190, 255], "color2": [0, 0, 80]}),
    "scanner": (scanner, {"en": "Scanner", "tr": "Tarayıcı"},
               {"en": "A light moving left and right", "tr": "Soldan sağa gidip gelen ışık"}, {"color": [255, 0, 0]}),
    "touch": (touch, {"en": "Touch", "tr": "Dokunuş"},
               {"en": "Glows as you use the keyboard or mouse", "tr": "Klavye veya fareyi kullandıkça parlar"}, {"color": [255, 60, 200], "color2": [30, 0, 90]}),
    "music": (music, {"en": "Music", "tr": "Müzik"},
               {"en": "Opens from the centre with the volume", "tr": "Çalan sesin şiddetiyle ortadan açılır"}, {"color": [255, 0, 120], "color2": [0, 60, 255]}),
    "load": (load, {"en": "Processor pulse", "tr": "İşlemci nabzı"},
               {"en": "Blue when idle, red and faster under load", "tr": "Boşta mavi, yük arttıkça kırmızı ve hızlı"}, {}),
    "day": (day, {"en": "Time of day", "tr": "Günün saati"},
               {"en": "Dawn, daylight, sunset and night colours", "tr": "Şafak, gündüz, gün batımı ve gece renkleri"}, {}),
}


class Renderer:
    def __init__(self):
        self.sensors = Sensors()

    def params(self, name, saved):
        return {"speed": 1.0, "brightness": 1.0, **EFFECTS[name][3], **saved.get(name, {})}

    def frame(self, name, saved, t, zones=3):
        f, p = EFFECTS[name][0], self.params(name, saved)
        colors = [f(t, z, p, self.sensors) for z in range(3)]
        if zones == 1:
            colors = [colors[1]] * 3
        return [scale(c, p["brightness"]) for c in colors]
