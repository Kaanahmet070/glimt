# Glimt

**English** · [Türkçe](README.tr.md)

Your lights show what [Claude Code](https://claude.com/claude-code) is doing: they ripple green when it finishes, glow orange while it waits for your answer, then go back to how they were.

![Glimt's window, with a live drawing of the lights in the room](docs/glimt.jpg)

| What happened | What you see |
|---|---|
| Message received | 🔵 two waves from the middle outwards |
| Finished | 🟢 rings opening from the middle |
| Waiting for your answer or permission | 🟠 calm waves until you reply |
| No reply for 2 minutes | 🟠 faster waves |
| No reply for another 30 minutes | 🔴 slow red waves |
| Stopped by an error | 🔴 two rings closing in from the edges |

Every colour, speed and time can be changed in the app and tried on the real lights.

## Install

Needs 64-bit Windows 10 or 11.

1. Download the zip from [Releases](https://github.com/Kaanahmet070/glimt/releases/latest) and extract it to a folder that can stay where it is.
2. Open `Glimt.exe`. The program is not signed, so Windows may show "Windows protected your PC" the first time; **More info → Run anyway** opens it.
3. Press **Connect** to connect Claude Code, then add your lights under **Lights**.

To update, exit Glimt from the ring next to the clock and extract the new zip over the old folder. Your settings are in `data` and are kept.

To remove Glimt, press **Disconnect** under Settings, exit it from the ring next to the clock, and delete the folder and shortcuts.

## Lights

| Light | What it needs | Tried on real hardware |
|---|---|---|
| Govee RGBIC strips | LAN Control switched on in the Govee Home app | H618C |
| Razer keyboards | Razer Synapse running | Yes |
| iStrip+ Bluetooth strips | The strip's Bluetooth address | Yes |
| Clevo laptop keyboards (such as Monster) | Control Center installed | One model, single-zone |
| Keyboards, mice, fans and more from other brands | [OpenRGB](https://openrgb.org) with its SDK server started | Not yet, only against a simulated server |
| [WLED](https://kno.wled.ge) strips | Their address on your network | Not yet, only against a simulated server |
| Anything in Home Assistant | A webhook automation | Not yet, only against a simulated server |

Something else? [One small Python file](docs/ADD-A-LIGHT.md) adds it. If you try one of the "not yet" lights, please [say how it went](https://github.com/Kaanahmet070/glimt/issues).

A signal never changes the settings saved in your lights or their own programs. It is shown on top, then the light is given back.

## Privacy

Everything stays on your computer and your own network. There is no account and no tracking. Glimt goes online only when you press **Check for updates**, or if you add a web address yourself.

## From a script

```
python\python.exe glimt.py send done
python\python.exe glimt.py send wait
python\python.exe glimt.py send stop
```

## Build it yourself

With Python 3.10 or newer; there are no packages to install. The C# compiler is part of Windows.

```
git clone https://github.com/Kaanahmet070/glimt.git
cd glimt
python tools/build.py
python -m unittest discover tests
```

| Folder | |
|---|---|
| `engine/` | Effects, the lights, the hook for Claude Code, and the local server behind the window |
| `engine/lights/` | Kinds of light that can be added |
| `ui/` | The interface |
| `app/` | The Windows program around it |
| `tools/` | Building and packaging |

To release a version, change `VERSION`, add its section to `CHANGELOG.md`, and push a tag such as `v1.1.0`. GitHub builds, tests and publishes the zip.

## License

[MIT](LICENSE). A hobby project, not affiliated with Anthropic, Govee, Razer or the other makers named here.
