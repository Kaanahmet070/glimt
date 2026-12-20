"""The signal effects. Every light draws from the same functions, so they move together."""
import math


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


class Solid:
    """Plain steady light while a colour is being picked in the panel."""
    name = "tune"
    KEEP = 15.0  # seconds it stays on after the last change

    def __init__(self, msg):
        self.e = {"kind": "solid"}
        self.duration = self.KEEP
        self.update(msg)

    def update(self, msg):
        self.color = tuple(int(c) for c in msg["color"])
        self.desk_color = tuple(int(c) for c in msg["desk_color"])
        self.laptop_color = tuple(int(c) for c in msg.get("laptop_color") or self.color)

    def intensity(self, t, p):
        return _ease(t / 0.3)

    rgb = Effect.rgb
