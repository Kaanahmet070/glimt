"""Connects Glimt to Claude Code by adding its hooks to Claude Code's own settings file."""
import json
import os
import shutil
import sys

from common import ROOT

SETTINGS = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"), "settings.json")
EVENTS = {"Stop": None, "StopFailure": None, "Notification": None, "PreToolUse": "AskUserQuestion", "PostToolUse": "*",
          "PostToolUseFailure": "*", "UserPromptSubmit": None}
OURS = ("glimt.py", "govee_signal.py")  # the second is the name from before there was an app


def _read():
    """{} when there is no file yet. A file that cannot be read is an error: it must not be overwritten."""
    if not os.path.exists(SETTINGS):
        return {}
    with open(SETTINGS, encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not isinstance(data.get("hooks", {}), dict):
        raise ValueError("unexpected settings file")
    return data


def _mine(hook):
    return any(name in str(hook.get("command", "")) for name in OURS)


def command():
    exe = os.path.join(os.path.dirname(sys.executable), "python.exe")
    q = lambda p: '"' + p.replace("\\", "/") + '"'
    return f"{q(exe)} {q(os.path.join(ROOT, 'glimt.py'))} hook"


def state():
    """connected | elsewhere (hooks of another copy) | off | unreadable"""
    try:
        found = [h["command"].replace("\\", "/") for groups in _read().get("hooks", {}).values()
                 for g in groups for h in g.get("hooks", []) if _mine(h)]
    except (OSError, ValueError, AttributeError, TypeError, KeyError):
        return "unreadable"
    if not found:
        return "off"
    return "connected" if all(ROOT.replace("\\", "/").lower() in c.lower() for c in found) else "elsewhere"


def _write(data):
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    if os.path.exists(SETTINGS):
        shutil.copyfile(SETTINGS, SETTINGS + ".before-glimt")
    tmp = SETTINGS + ".glimt.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, SETTINGS)


def _without(data):
    hooks = {}
    for event, groups in data.get("hooks", {}).items():
        kept = []
        for g in groups:
            rest = [h for h in g.get("hooks", []) if not _mine(h)]
            if rest or not g.get("hooks"):
                kept.append({**g, "hooks": rest} if g.get("hooks") else g)
        if kept:
            hooks[event] = kept
    out = {**data, "hooks": hooks}
    if not hooks:
        del out["hooks"]
    return out


def connect():
    data = _without(_read())
    hooks = data.setdefault("hooks", {})
    for event, matcher in EVENTS.items():
        group = {"hooks": [{"type": "command", "command": command(), "timeout": 10}]}
        hooks.setdefault(event, []).append({"matcher": matcher, **group} if matcher else group)
    _write(data)


def disconnect():
    _write(_without(_read()))
