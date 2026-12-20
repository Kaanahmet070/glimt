"""Where everything lives, and the few helpers every part uses.

Code and personal data are kept apart: settings, the device address and the log are in data/,
which is never part of the repository or of a release.
"""
import ctypes
import datetime
import json
import os
import shutil

ENGINE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(ENGINE)
UI = os.path.join(ROOT, "ui")
DATA = os.path.join(ROOT, "data")
CONFIG_PATH = os.path.join(DATA, "config.json")
DEVICE_PATH = os.path.join(DATA, "device.json")
LOG_PATH = os.path.join(DATA, "glimt.log")
EXAMPLE_PATH = os.path.join(ROOT, "config.example.json")

os.makedirs(DATA, exist_ok=True)
if not os.path.exists(CONFIG_PATH) and os.path.exists(EXAMPLE_PATH):  # first run
    shutil.copyfile(EXAMPLE_PATH, CONFIG_PATH)


def language(cfg=None):
    """"tr" or "en": what was chosen in the app, else the language of Windows."""
    chosen = (load_json(CONFIG_PATH, {}) if cfg is None else cfg).get("lang")
    if chosen in ("tr", "en"):
        return chosen
    return "tr" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x1F else "en"


def version():
    try:
        with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "0"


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
    """Written next to the file and swapped in, so a reader never sees half of it."""
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)
