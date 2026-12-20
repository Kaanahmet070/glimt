# Add a light

If your light works with OpenRGB, WLED or Home Assistant, add it in the app under **Lights**; you do not need this page.

Anything else takes one Python file in `data/lights/` (**Lights → Open the add-ons folder**). It appears under **Add a light** the next time you open the Lights page. An add-on is a program that runs on your computer, so only use files you trust.

## The smallest light

```python
NAME = "My lamp"
FIELDS = [{"key": "host", "type": "text", "label": "Address", "default": "192.168.0.10"}]


class Light:
    def __init__(self, settings):
        self.host = settings["host"]

    def open(self):
        ...  # connect, and remember what the lamp shows now

    def show(self, colors):
        r, g, b = colors[0]
        ...  # send the colour

    def close(self):
        ...  # put back what it showed before
```

[`examples/my_light.py`](../examples/my_light.py) is a working one that writes to the log. The built-in kinds in [`engine/lights/`](../engine/lights) are made the same way.

## What the file contains

| Name | |
|---|---|
| `NAME` | Shown in the app. Text, or `{"en": "...", "tr": "..."}` |
| `ABOUT`, `HELP` | Optional. What it is for, and what must be set up first |
| `FIELDS` | The settings people fill in: `key`, `type` (`text` or `number`), `label`, and optionally `default`, `example`, `hint` |
| `Light(settings)` | Gets a dictionary with a value for every field |

## What `Light` does

| Method | |
|---|---|
| `open()` | Connect. Raise an error if the light is not there. Glimt tries again every 5 seconds and shows the error under **Test** |
| `show(colors)` | One `(r, g, b)` for each point, 0 to 255. Called `fps` times a second |
| `close()` | Put the light back the way it was and disconnect |

Optional attributes, set on the class or in `__init__` or `open()`:

| Attribute | Default | |
|---|---|---|
| `points` | 1 | How many LEDs, in a row. The effects run along them from the middle outwards |
| `positions` | from `points` | For other shapes: the distance of each LED from the middle, 0 to 1 |
| `fps` | 25 | How many frames a second the light can take |
| `gamma` | 1.8 | Higher makes the dark parts darker. Use 1 for screens |

## Lights that only need to know what happened

If the light draws its own effects, write `signal` instead of `show`:

```python
    def signal(self, name, color):
        ...  # name is wait, wait_urgent, wait_late, done, ack or error, and "" when it is over
```

## Good to know

- Every light runs on its own, so waiting for a slow one does not hold up the others.
- Use only Python's own library: the app's Python has no other packages.
- `from common import log` writes to `data/glimt.log`.

Made one that others could use? A pull request that adds it to `engine/lights/` is welcome.
