"""An example light. Copy this file to data/lights/, rename it, and it shows up in Glimt under "Add a light".

This one only writes what it would show to data/glimt.log. Replace the three methods with your own device.
"""
from common import log

NAME = {"en": "My light", "tr": "Benim ışığım"}
ABOUT = {"en": "Writes its colours to the log", "tr": "Renklerini günlüğe yazar"}
FIELDS = [{"key": "points", "type": "number", "label": {"en": "Number of LEDs", "tr": "LED sayısı"}, "default": 8}]


class Light:
    fps = 4  # how many frames a second your device can take

    def __init__(self, settings):
        self.points = int(settings["points"])

    def open(self):
        """Connect. Raise an error if the device is not there; Glimt tries again later."""
        log("my light: opened")

    def show(self, colors):
        """One (r, g, b) per LED, each 0-255."""
        log("my light: " + " ".join("%02x%02x%02x" % c for c in colors))

    def close(self):
        """Put the device back the way it was."""
        log("my light: closed")
