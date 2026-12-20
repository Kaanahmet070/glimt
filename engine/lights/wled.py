"""WLED: ESP32/ESP8266 strips on the local network. Uses WLED's realtime UDP input, which hands the
strip back to its own effect by itself when we stop."""
import json
import socket
import urllib.request

NAME = {"en": "WLED strip", "tr": "WLED şerit"}
ABOUT = {"en": "Any strip run by a WLED controller on your network", "tr": "Ağındaki WLED denetleyicisine bağlı her şerit"}
FIELDS = [{"key": "host", "type": "text", "label": {"en": "Address", "tr": "Adres"}, "example": "wled.local",
           "required": True}]
PORT, PER_PACKET = 21324, 480


class Light:
    fps = 30
    gamma = 1.8

    def __init__(self, settings):
        self.host = settings["host"].replace("http://", "").strip("/ ")

    def open(self):
        with urllib.request.urlopen(f"http://{self.host}/json/info", timeout=4) as r:
            self.points = max(1, int(json.loads(r.read())["leds"]["count"]))
        self.addr = (socket.gethostbyname(self.host.split(":")[0]), PORT)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def show(self, colors):
        for at in range(0, len(colors), PER_PACKET):  # DNRGB: start index, then three bytes per LED
            part = colors[at:at + PER_PACKET]
            self.sock.sendto(bytes([4, 2, at >> 8, at & 255]) + bytes(v for c in part for v in c), self.addr)

    def close(self):
        if hasattr(self, "sock"):
            self.sock.sendto(bytes([4, 0, 0, 0, 0, 0, 0]), self.addr)  # no waiting time: back to its own effect now
            self.sock.close()
