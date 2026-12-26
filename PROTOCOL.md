# The K5 / K5V2 USB protocol

How the Cherry Xtrfy K5V2 Compact talks to a PC, worked out by reading the code of its firmware and of Cherry's
public updater. Unofficial. **Read [What can break the keyboard](#what-can-break-the-keyboard) before sending anything.**

Evidence, per item: **H** confirmed on hardware (one K5V2, US layout, firmware 1.05), **C** read from the firmware's code only.

## Interface

USB `1C6C:C00C`, product string `K5 RGB`. Interface 3 is a HID collection with usage `0001:0000` and 64-byte input and
output reports with no report ID (Windows adds a leading zero byte). It is separate from typing.

## Commands

The first byte is the command. Numbers are little-endian. Replies are always 64 bytes. `F0` to `F3` repeat the
command in the first byte; the others don't.

| Send | Does | Reply | |
|---|---|---|---|
| `EE …` | Echo | the same bytes | H |
| `F0` | Firmware version | `F0 01 00 05` | H |
| `01` | Read key swaps | count, then 4 bytes per swap | H |
| `02 n (bitA colA bitB colB)×n` | Set key swaps, 15 at most. Applies at once and saves all settings | none | H |
| `03` / `04 v` | Read / set a flag that seems to concern typing during a macro | value / none | C |
| `05` | Layout: `68` US (ANSI), `69` ISO, `6A` unknown | value | H (US) |
| `07` | Reload a data table at `10000` that nothing else uses | zeros | C |
| `F3 len 03 00 addr32` | Read flash, 56 bytes at most | `F3 01 data` | H |
| `F1 03 00 00 size32 addr32` | Erase flash in 2 KB pages. **Size 0 erases `F000` bytes** | `F1 01` | H |
| `F2 len 00 00 addr32 data` | Write flash, 56 bytes at most, 4-byte aligned | `F2 01` if it verified | H |

## What can break the keyboard

- **`F4`** restarts into the updater: it changes the chip's configuration to boot from the bootloader area. On the
  keyboard tested, that area (`100000`) reads back blank. Either it can't be read or it is empty, and if it is empty the
  keyboard would not start again. Untested, for that reason.
- **`F1 01`** erases the bootloader area.
- **`F1 03` / `F2`** with the wrong address can overwrite the firmware.
- **`F3`** with a length over 56 writes past its buffer.

K5 Studio passes every packet through `check_packet` in [`protocol.py`](k5studio/protocol.py), which refuses all of these
and any erase or write outside the macro area and the settings page. Please keep it that way in anything built on this.

## Flash

| Address | Holds |
|---|---|
| `00000`-`0FFFF` | Firmware |
| `10000`-`1EFFF` | Macros M1 to M5, `3000` bytes each |
| `1F000`-`1F7FF` | Settings page; the settings block is at `1F200` |

### Settings block (`118` bytes at `1F200`)

Loaded when the keyboard starts. If the marker is wrong, it goes back to factory settings.

| Offset | Field |
|---|---|
| `00`-`09` | Marker `COFSIDE000` |
| `0A` | Mode: 1 wave, 2 own colors, 5 key mask. Bit 7 set: lights off |
| `0B` | Typing effect, 0 to 5; 6 is off |
| `10`-`1F` | Key mask: byte = matrix column, bit = matrix row |
| `22` | 1: 6-key rollover |
| `26` | Wave effect, 0 to 6 |
| `28`-`D1` | Colors: 5 rows × 17 columns, 16 bits each: red in bits 0-4, green 5-10, blue 11-15 |
| `D2` | Brightness, 0 to 32 in steps of 4 |
| `D3`, `D4`-`10F` | Number of key swaps, then 4 bytes each: `bitA colA bitB colB` |
| `112` | Key release: 2 fast, 4 slow |
| `113` | Effect delay, 0 (fastest) to 7 |
| `114` / `115` / `116` | 1: Fn on left Alt / USB 3 light power / Esc types `~` |

The color table is by position, and wide keys have extra cells: see [`layout.py`](k5studio/layout.py). USB 3 mode roughly
doubles the limit on the light all keys can give together.

### Macros

`MACRO`, number of steps (16 bits), speed (8 bits: the delay is multiplied by this and divided by 10), then:

| Step | Means |
|---|---|
| `01 delay32 bitmap(16)` | Wait, then hold exactly these keys (same bitmap as the key mask) |
| `02 delay32` | Wait, then release everything. The keyboard writes this for every "all keys up", also in the middle |
| `00` | End |

Delays are in milliseconds. Macros are read from flash as they play, so a new one works at once.

## Applying settings without unplugging

No safe command reloads the settings block. The firmware feeds its watchdog about every 0.1 s, but not while it is
erasing flash, which takes about 27 ms a page. Erasing 22 unused macro pages with a single `F1 03` outlasts the watchdog,
so the chip restarts as if it had just been plugged in, about 1.5 s later (H). K5 Studio stores any macros in the way
on the PC first, and writes them back afterwards.

## Effects

The light code runs every 2 ms and a full frame reaches the keys every 36 ms. Lights are sent as green, red, blue. A wave
step takes 6 ms × (delay + 1). `effects.bin` holds what the firmware's own code computed for each effect, run in an
emulator: colors only, no firmware. [`effects.py`](k5studio/effects.py) describes its layout.

## Open questions

- Is the bootloader area really empty, or only unreadable?
- What `03` / `04` do in use, and layout code `6A`.
- ISO layouts: the firmware has separate key and color tables for them, which K5 Studio doesn't use yet.
