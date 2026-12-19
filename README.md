# Claude Status Lights

**English** · [Türkçe](README.tr.md)

See what [Claude Code](https://claude.com/claude-code) is doing without looking at the terminal. Hooks turn its events into light effects on a Govee LED strip and a Razer keyboard, drawn together frame by frame.

![The effect panel, with a live preview of the strip and the keyboard](docs/panel.png)

| Event | Effect |
|---|---|
| Message received | 🔵 two waves flow out from the centre |
| Task finished | 🟢 rings open from the centre |
| Waiting for your answer or permission | 🟠 continuous waves until you reply |
| No reply for 2 minutes | 🟠 the waves speed up |
| No reply for another 30 minutes | 🔴 slow red waves |
| Stopped by an error | 🔴 two rings close in from the edges |

When nothing is left to show, the strip returns to its previous colour and brightness, and the keyboard goes back to its Synapse lighting.

## Requirements

- Windows and Python 3.10 or newer. There are no packages to install.
- A Govee strip with **LAN Control** switched on in the Govee Home app. Developed on an H618C; other models are untested.
- Optional: a Razer keyboard with Razer Synapse running.

## Setup

1. Clone the repository:
   ```
   git clone https://github.com/Kaanahmet070/claude-status-lights.git
   ```
2. Check that the strip is found. Its address is discovered automatically:
   ```
   python govee_signal.py status
   ```
3. Copy the entries from [`hooks.example.json`](hooks.example.json) into `~/.claude/settings.json`, and replace the path with your own. If you already have hooks, add these next to them.

The first run creates `config.json` from `config.example.json`. If you own several Govee devices, put the strip's model in `sku`.

## Effect panel

Run `panel.bat` or `python panel.py`, then open <http://127.0.0.1:8765>. You can change colours, speeds and durations, watch a live preview, and try effects on the real lights. The panel's interface is in Turkish, and it is only reachable from your own computer.

## Try it by hand

```
python govee_signal.py send done
python govee_signal.py preview wait 8
python govee_signal.py send stop
```

## How it works

Each hook call sends a small message to a background process, starting it if needed. That process owns both devices, draws the same effect function on each, then restores them and exits. The strip is driven over the local network and the keyboard through the Razer Chroma SDK, so no cloud account or API key is needed.

| File | Purpose |
|---|---|
| `govee_signal.py` | Effects, background process and hook handling |
| `razer_keyboard.py` | Razer Chroma connection |
| `panel.py`, `panel.html` | Effect panel |

## License

[MIT](LICENSE). This is an unofficial hobby project, not affiliated with Anthropic, Govee or Razer.
