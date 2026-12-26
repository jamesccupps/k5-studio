"""Key positions of the K5 Compact (US/ANSI, 67 keys).

Every key has three addresses:
  name        what the app calls it
  (bit, col)  its place in the keyboard's switch matrix (key swaps, macros, mask)
  colour cell its place in the 5 x 17 colour table inside the settings block
Both lookups come from the firmware's own tables.
"""
ROWS, COLS = 5, 17

# name, width in key units, matrix (col << 4 | bit), HID usage
_LAYOUT = [
    [("Esc", 1, 0x10, 0x29)] + [(c, 1, m, u) for c, m, u in zip(
        "1234567890-=", (0x31, 0x41, 0x51, 0x61, 0x71, 0x81, 0x91, 0xA1, 0xB1, 0xC1, 0xD1, 0xE1),
        (0x1E, 0x1F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x2D, 0x2E))]
    + [("Backspace", 2, 0x37, 0x2A), ("Del", 1, 0x56, 0x4C)],
    [("Tab", 1.5, 0x22, 0x2B)] + [(c, 1, m, u) for c, m, u in zip(
        "QWERTYUIOP[]", (0x32, 0x42, 0x52, 0x62, 0x72, 0x82, 0x92, 0xA2, 0xB2, 0xC2, 0xD2, 0xE2),
        (0x14, 0x1A, 0x08, 0x15, 0x17, 0x1C, 0x18, 0x0C, 0x12, 0x13, 0x2F, 0x30))]
    + [("\\", 1.5, 0xF2, 0x31), ("PgUp", 1, 0x67, 0x4B)],
    [("Caps", 1.75, 0x23, 0x39)] + [(c, 1, m, u) for c, m, u in zip(
        "ASDFGHJKL;'", (0x33, 0x43, 0x53, 0x63, 0x73, 0x83, 0x93, 0xA3, 0xB3, 0xC3, 0xD3),
        (0x04, 0x16, 0x07, 0x09, 0x0A, 0x0B, 0x0D, 0x0E, 0x0F, 0x33, 0x34))]
    + [("Enter", 2.25, 0xF3, 0x28), ("PgDn", 1, 0x76, 0x4E)],
    [("LShift", 2.25, 0x24, 0xE1)] + [(c, 1, m, u) for c, m, u in zip(
        "ZXCVBNM,./", (0x44, 0x54, 0x64, 0x74, 0x84, 0x94, 0xA4, 0xB4, 0xC4, 0xD4),
        (0x1D, 0x1B, 0x06, 0x19, 0x05, 0x11, 0x10, 0x36, 0x37, 0x38))]
    + [("RShift", 1.75, 0xF4, 0xE5), ("Up", 1, 0x55, 0x52)],
    [("LCtrl", 1.25, 0x25, 0xE0), ("LWin", 1.25, 0x26, 0xE3), ("LAlt", 1.25, 0x35, 0xE2),
     ("Space", 6.25, 0x46, 0x2C), ("AltGr", 1, 0xB5, 0xE6), ("Fn", 1, 0xB6, 0x00),
     ("RCtrl", 1, 0xC6, 0xE4), ("Left", 1, 0xD5, 0x50), ("Down", 1, 0xD6, 0x51), ("Right", 1, 0xE5, 0x4F)],
]

# Firmware table: [bit * 16 + col] -> col << 3 | row of the colour cell (row 7 = no light)
_CELL = bytes.fromhex(
    "07080707070707070707070707070707" "07240710182028303840485058606807"
    "07440911192129313941495159616971" "07070a121a222a323a424a525a62076a"
    "07070307131b232b333b434b535b0763" "0707041407730707070707" "4c07647407"
    "07070c073480078207070754" "5c6c0707" "07070770070781070707070707070707")
assert len(_CELL) == 128


class Key:
    def __init__(self, name, x, y, w, matrix, usage):
        self.name, self.x, self.y, self.w, self.usage = name, x, y, w, usage
        self.bit, self.col = matrix & 15, matrix >> 4
        v = _CELL[self.bit * 16 + self.col]
        self.cell = (v & 7, v >> 3)

    def __repr__(self):
        return f"<Key {self.name}>"


KEYS = []
for _y, _row in enumerate(_LAYOUT):
    _x = 0.0
    for _name, _w, _m, _u in _row:
        KEYS.append(Key(_name, _x, _y, _w, _m, _u))
        _x += _w
WIDTH = 16.0

# What Fn does with each key: (label on the front of the key, what it does, group)
FN = {
    "Esc": ("` ~", "Types ` (or ~ with Shift)", "keys"),
    "Backspace": ("FACTORY RESET", "Hold 2 seconds: factory reset. Clears your settings and macros!", "danger"),
    "Del": ("6/NKEY", "Switch between 6-key and N-key rollover", "keys"),
    "Tab": ("Calc", "Open the calculator", "media"),
    "Q": ("Scroll ↑", "Mouse: scroll up", "mouse"), "W": ("Mouse ↑", "Mouse: move up", "mouse"),
    "E": ("Scroll ↓", "Mouse: scroll down", "mouse"),
    "R": ("K-FAST", "Fast key release", "keys"), "T": ("K-SLOW", "Slow key release (if keys double-type)", "keys"),
    "Y": ("Stop", "Media: stop", "media"), "U": ("Prev", "Media: previous track", "media"),
    "I": ("Play", "Media: play / pause", "media"), "O": ("Next", "Media: next track", "media"),
    "P": ("PAUSE", "Pause key", "keys"), "[": ("INS", "Insert key", "keys"),
    "]": ("PRTSC", "Print Screen key", "keys"), "PgUp": ("HOME", "Home key", "keys"),
    "Caps": ("LED ON/OFF", "Lights on / off", "light"),
    "A": ("Mouse ←", "Mouse: move left", "mouse"), "S": ("Mouse ↓", "Mouse: move down", "mouse"),
    "D": ("Mouse →", "Mouse: move right", "mouse"),
    "F": ("Light +", "Brighter", "light"), "G": ("Light −", "Dimmer", "light"),
    "H": ("Typing", "Next typing effect (the 7th is off)", "light"),
    "J": ("Wave", "Next wave effect", "light"), "K": ("K-LED", "Show your own colors", "light"),
    "L": ("K-MASK", "Key mask: only your colored keys work", "light"),
    ";": ("K-COLOR", "Color single keys: press the keys, then Fn, then pick a color", "light"),
    "'": ("BG COLOR", "Color all keys: pick a color (Space shows more)", "light"),
    "Enter": ("Mute", "Mute the sound", "media"), "PgDn": ("END", "End key", "keys"),
    "LShift": ("E-SPEED +", "Lighting effects faster", "light"),
    "Z": ("L click", "Mouse: left click", "mouse"), "X": ("Middle", "Mouse: middle click", "mouse"),
    "C": ("R click", "Mouse: right click", "mouse"),
    "V": ("VERSION", "Types the firmware version", "keys"), "B": ("CLEAR ALL", "Clear your own colors", "danger"),
    "RShift": ("Menu", "Open the right-click menu", "keys"), "Up": ("Vol +", "Volume up", "media"),
    "LCtrl": ("E-SPEED −", "Lighting effects slower", "light"),
    "LWin": ("WIN LOCK", "Turn the Windows key off / on", "keys"),
    "LAlt": ("FN ↻", "Hold 5 seconds: left Alt becomes Fn", "keys"),
    "AltGr": ("ESC ↻", "Hold 5 seconds: Esc types ~ (hold again to undo)", "keys"),
    "Fn": ("ALT ↻", "If you moved Fn to left Alt: hold both 5 seconds to move it back", "keys"),
    "RCtrl": ("USB 2/3", "Hold 3 seconds: switch between USB 2 and USB 3 brightness", "light"),
    "Left": ("M-SPD −", "Last macro slower", "macro"), "Down": ("Vol −", "Volume down", "media"),
    "Right": ("M-SPD +", "Last macro faster", "macro"),
}
for _i, _c in enumerate("1234567890-=", 1):
    FN[_c] = (f"F{_i}", f"F{_i} key", "keys")
for _i, _c in enumerate("NM,./", 1):
    FN[_c] = (f"M{_i}", f"Play macro M{_i}. Hold 2 seconds to record it, then press Fn to finish", "macro")

BY_NAME = {k.name: k for k in KEYS}
BY_MATRIX = {(k.bit, k.col): k for k in KEYS}


def _nearest(row, col):
    mine = [k for k in KEYS if k.cell[0] == row]
    return min(mine, key=lambda k: (abs(k.cell[1] - col), k.cell[1]))


# Wide keys have extra lights in cells with no key of their own: they follow the nearest key.
CELL_OWNER = {(r, c): _nearest(r, c) for r in range(ROWS) for c in range(COLS)}


def keys_to_bitmap(keys):
    b = bytearray(16)
    for k in keys:
        b[k.col] |= 1 << k.bit
    return bytes(b)


def bitmap_to_keys(bitmap):
    return [k for k in KEYS if bitmap[k.col] >> k.bit & 1]
