"""Webhook: tells another program what happened and lets it decide what its lights do."""
import json
import urllib.request

NAME = {"en": "Home Assistant or web address", "tr": "Home Assistant veya web adresi"}
ABOUT = {"en": "Sends every signal to an address, for lights Glimt cannot reach itself",
         "tr": "Glimt'in doğrudan ulaşamadığı ışıklar için her sinyali bir adrese gönderir"}
HELP = {"en": "In Home Assistant, make an automation with a Webhook trigger and paste its address here.",
        "tr": "Home Assistant'ta Webhook tetikleyicili bir otomasyon oluştur ve adresini buraya yapıştır."}
FIELDS = [{"key": "url", "type": "text", "label": {"en": "Address", "tr": "Adres"}, "required": True,
           "example": "http://homeassistant.local:8123/api/webhook/..."}]


class Light:
    def __init__(self, settings):
        self.url = settings["url"]
        if not self.url.startswith(("http://", "https://")):
            raise ValueError("the address must start with http:// or https://")

    def open(self):
        pass

    def signal(self, name, color):
        """name: wait, wait_urgent, wait_late, done, ack, error, or "" when the lights go back to normal"""
        body = json.dumps({"signal": name or "normal", "color": list(color) if color else None}).encode()
        req = urllib.request.Request(self.url, data=body, method="POST",
                                     headers={"Content-Type": "application/json", "User-Agent": "Glimt"})
        urllib.request.urlopen(req, timeout=5).close()

    def close(self):
        pass
