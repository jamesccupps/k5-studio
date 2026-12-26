# K5 Studio

[![Latest release](https://img.shields.io/github/v/release/jamesccupps/k5-studio?label=release)](https://github.com/jamesccupps/k5-studio/releases/latest)
[![tests](https://github.com/jamesccupps/k5-studio/actions/workflows/tests.yml/badge.svg)](https://github.com/jamesccupps/k5-studio/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

The settings app the **Cherry Xtrfy K5V2 Compact** never came with. Set the lighting, a color for every key, macros and key
swaps from Windows, instead of memorizing Fn shortcuts. Everything is saved in the keyboard, so it stays when you plug it
into another PC.

**[⬇ Download for Windows](https://github.com/jamesccupps/k5-studio/releases/latest/download/K5Studio-Setup.exe)**
(`K5Studio-Setup.exe`, Windows 10 or 11, 64-bit) ·
[Portable zip](https://github.com/jamesccupps/k5-studio/releases/latest/download/K5Studio-win64.zip) ·
[All releases](https://github.com/jamesccupps/k5-studio/releases) ·
[Website](https://jamesccupps.github.io/k5-studio/)

![The Lighting page: the whole keyboard drawn in blue with a colored ripple spreading from two keys, and below it the switches, color swatches, themes and typing effects](site/images/lighting.png)

<sub>Shown with a simulated keyboard.</sub>

- **A color for every key.** Click or drag over keys and pick a color, or use a theme: Rainbow, Fire, Ocean and more.
- **See effects before you save.** All seven waves and six typing effects play live in the window, recorded from the
  keyboard's own lighting code. Click a key, or just type, to try a typing effect.
- **Macros.** Make M1 to M5 type a text or repeat what you record, and preview them key by key.
- **Swap keys.** Up to 15 pairs, stored in the keyboard. The keyboard could always do this, but the manual doesn't say so.
- **Profiles.** Keep a setup per game or mood and switch with one click.
- **Every Fn shortcut** on a picture of the keyboard, with how long to hold it.
- **The rest of the Fn settings too:** key mask, 6-key rollover, key release speed, Fn on left Alt, Esc as `~`, USB 3 mode.
- **Nothing in the background:** no account, no network access, no service, no driver. Pure Python standard library.

![The Diagonal wave effect sweeping a rainbow across the keyboard](site/images/wave.gif)

> [!WARNING]
> Unofficial, and not affiliated with Cherry or Xtrfy. The protocol was reverse-engineered and tested on **one keyboard**:
> a K5V2 with the US layout and firmware 1.05. Use at your own risk.
>
> - It writes only to the memory the Fn shortcuts themselves use, never to the firmware, and backs up your settings before
>   every save.
> - Don't unplug the keyboard while it's saving. If a save is cut short, it should start with factory settings.

## Will it work with mine?

| Keyboard | |
|---|---|
| K5V2 Compact, US layout, firmware 1.05 | Tested |
| K5 or K5V2 Compact, US layout, firmware 1.04 | Should work: the code is the same. Untested |
| European (ISO) layouts | Connects, but won't save yet |
| Other firmware | Connects, but won't save |

Not sure about your firmware? The app shows it at the bottom left, or press **Fn + V** in a text document. If yours
won't save, a [keyboard report](https://github.com/jamesccupps/k5-studio/issues/new/choose) helps.

## Install

**Installer (recommended):** download [`K5Studio-Setup.exe`](https://github.com/jamesccupps/k5-studio/releases/latest/download/K5Studio-Setup.exe) and run it.

- It installs for your Windows user only, with no admin prompt, into `%LOCALAPPDATA%\Programs\K5 Studio`.
- It adds a Start menu shortcut (and a desktop one if you tick it) and appears in **Settings → Apps** for uninstalling.
- Profiles and backups are kept in `%APPDATA%\K5 Studio`, and uninstalling leaves them there.
- This version **isn't code-signed yet**, so Windows may show *Windows protected your PC*. Download it only from this
  repository, compare its SHA-256 with `SHA256SUMS.txt` in the release if you like, then choose **More info → Run anyway**.
  If Smart App Control blocks it, run K5 Studio from source instead.

**Portable:** download [`K5Studio-win64.zip`](https://github.com/jamesccupps/k5-studio/releases/latest/download/K5Studio-win64.zip), unzip it somewhere of your
own and run `K5Studio.exe`. It keeps its profiles and backups in its own folder.

**From source:** Python 3.10 or newer, nothing to `pip install`. `git clone https://github.com/jamesccupps/k5-studio`, then double-click `K5 Studio.bat`.

## Use

1. On **Lighting**, choose keys on the picture and click a color, or pick a wave effect.
2. Click **Save to keyboard** (Ctrl+S). The keyboard restarts to use the new settings, so it stops typing for 2 to 6
   seconds.

- **Save to keyboard** saves everything you changed. If that's only **macros** or **key swaps**, there's no restart. Play a macro with **Fn + N M , . /**.
- **Key mask** makes only the keys you choose work. **Fn + K** turns it off.
- **Profiles** keep lighting, colors and key settings. Macros stay as they are.
- Don't put passwords in macros: anyone using the keyboard can play them.
- **Backups:** your settings and macros are copied before every save. Load one with **Profiles → Load a backup file**.
- If you unplug the keyboard in the middle of a save, open K5 Studio again: it offers to put your settings and macros back.

![The Fn shortcuts page: every key colored by what it does with Fn, with an explanation of the key under the pointer](site/images/fn-shortcuts.png)

What it can't do: lock the Windows key (the keyboard never stores that, so use **Fn + left Windows key**), or change
lights live without a save.

## How it works

The commands, memory layout and macro format are in [PROTOCOL.md](PROTOCOL.md), including the ones that can **permanently
break the keyboard**. Read that before building on it: Cherry's own firmware updater uses one of them, and K5 Studio
refuses to send any.

```
main.py, K5 Studio.bat   start here
k5studio/
  hidio.py               USB access through hid.dll and setupapi
  protocol.py            commands, and the check every packet passes
  settings.py, macros.py what the keyboard stores
  layout.py              key positions and Fn shortcuts
  effects.py, .bin       recorded light effects
  gui.py, widgets.py     the window
  looks.py               themes and key groups
  paths.py               where profiles and backups are kept
tests/                   no keyboard required
packaging/               the installer, the portable zip and signing
site/                    the website
```

```bash
py -3 -m unittest discover -s tests -t .
```

The tests run against a simulated keyboard that follows the firmware's own command handling, and CI runs them on Windows
with Python 3.10 to 3.14. They also build the installer and the zip, then install, run and remove them.

## License

MIT. See [LICENSE](LICENSE), and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) for what the Windows program bundles.
Cherry, Xtrfy and K5 are trademarks of their owners.
