"""Macro slots M1-M5: 0x3000 bytes each from flash 0x10000.

"MACRO", count (u16), speed (u8, 10 = as recorded), then steps:
  01 delay(u32) keys-held bitmap(16)   wait, then hold exactly these keys
  02 delay(u32)                        wait, then release everything (the keyboard also uses it mid-macro)
  00                                   end
"""
from .layout import BY_NAME, bitmap_to_keys, keys_to_bitmap

BASE, SLOT_SIZE, SLOTS = 0x10000, 0x3000, 5
MAGIC = b"MACRO"
NORMAL_SPEED = 10
MAX_STEPS = (SLOT_SIZE - 0x20) // 21

_SHIFTED = dict(zip('!@#$%^&*()_+{}|:"<>?', "1234567890-=[]\\;',./"))


def text_to_steps(text, hold=15, gap=15):
    """[(delay_ms, [keys held])] that type `text` on a US layout."""
    steps = []
    for ch in text:
        shift = ch in _SHIFTED or ch.isupper()
        name = {" ": "Space", "\n": "Enter", "\t": "Tab"}.get(ch) or _SHIFTED.get(ch) or ch.upper()
        if name not in BY_NAME:
            raise ValueError(f"the keyboard can't type {ch!r} in a macro")
        key, lead = BY_NAME[name], gap
        if shift:
            steps.append((gap, [BY_NAME["LShift"]]))
            steps.append((hold, [BY_NAME["LShift"], key]))
        else:
            steps.append((lead, [key]))
        steps.append((hold, []))
    return steps


def combo_to_steps(names, hold=30):
    keys, steps = [BY_NAME[n] for n in names], []
    for i in range(len(keys)):
        steps.append((10, keys[:i + 1]))
    return steps + [(hold, [])]


def encode(steps, speed=NORMAL_SPEED):
    if not steps:
        return b"\0" * 8
    if len(steps) > MAX_STEPS:
        raise ValueError(f"macro is too long ({len(steps)} steps, the most is {MAX_STEPS})")
    if steps[-1][1]:
        steps = steps + [(30, [])]
    out = bytearray(MAGIC + len(steps).to_bytes(2, "little") + bytes([speed]))
    for i, (delay, keys) in enumerate(steps):
        delay = max(1, int(delay))
        if i == len(steps) - 1:
            out += b"\x02" + delay.to_bytes(4, "little")
        else:
            out += b"\x01" + delay.to_bytes(4, "little") + keys_to_bitmap(keys)
    return bytes(out + b"\0")


def decode(raw):
    """-> (steps, speed); ([], 10) for an empty slot."""
    if raw[:5] != MAGIC or len(raw) < 8:
        return [], NORMAL_SPEED
    steps, i = [], 8
    for _ in range(int.from_bytes(raw[5:7], "little")):
        if i + 5 > len(raw) or raw[i] not in (1, 2):
            break
        delay = int.from_bytes(raw[i + 1:i + 5], "little")
        if raw[i] == 2:
            steps.append((delay, []))
            i += 5
            continue
        if i + 21 > len(raw):
            break
        steps.append((delay, bitmap_to_keys(raw[i + 5:i + 21])))
        i += 21
    return steps, raw[7]


def describe(steps):
    out, held = [], []
    for _, keys in steps:
        out += [k.name for k in keys if k not in held]
        held = keys
    return " ".join(out)
