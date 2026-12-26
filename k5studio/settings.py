"""The K5's saved settings: a 0x118-byte block at flash 0x1F200."""
from .layout import BY_MATRIX, CELL_OWNER, COLS, KEYS, ROWS, bitmap_to_keys, keys_to_bitmap

SIZE = 0x118
MAGIC = b"COFSIDE000"
MAX_SWAPS = 15

MODE_WAVE, MODE_CUSTOM, MODE_MASK = 1, 2, 5
LIGHTS_OFF = 0x80


class BadSettings(ValueError):
    pass


class BlankSettings(BadSettings):
    """The block was erased and never written: a save was cut short."""


def _field(offset, top, doc):
    def get(self):
        return min(self.raw[offset], top)

    def put(self, value):
        if not 0 <= int(value) <= top:
            raise ValueError(f"{doc} must be 0-{top}")
        self.raw[offset] = int(value)
    return property(get, put, doc=doc)


def rgb_to_565(rgb):
    r, g, b = rgb
    return round(r * 31 / 255) | round(g * 63 / 255) << 5 | round(b * 31 / 255) << 11


def rgb_from_565(v):
    return round((v & 31) * 255 / 31), round((v >> 5 & 63) * 255 / 63), round((v >> 11) * 255 / 31)


class Settings:
    """Edits only the fields we understand; every other byte is kept as it was."""

    typing_effect = _field(0x0B, 6, "typing effect")
    wave_effect = _field(0x26, 6, "wave effect")

    def __init__(self, raw):
        if len(raw) != SIZE:
            raise BadSettings("wrong settings size")
        if not bytes(raw).strip(b"\xff"):
            raise BlankSettings("the keyboard's settings are blank")
        if bytes(raw[:10]) != MAGIC:
            raise BadSettings("this is not a K5 settings block")
        self.raw = bytearray(raw)

    @classmethod
    def example(cls):
        """A plausible block for trying the window without a keyboard."""
        raw = bytearray(SIZE)
        raw[:10] = MAGIC
        raw[0x0A], raw[0x0B], raw[0xD2], raw[0x112] = MODE_CUSTOM, 6, 32, 2
        return cls(raw)

    def copy(self):
        return Settings(bytes(self.raw))

    def __eq__(self, other):
        return isinstance(other, Settings) and self.raw == other.raw

    def __bytes__(self):
        return bytes(self.raw)

    def with_choices_of(self, other):
        """This keyboard's block with every setting we understand taken from `other` (a profile or a
        backup, so checked field by field); bytes we don't understand stay as they are here."""
        new = self.copy()
        new.raw[0x28:0xD2] = other.raw[0x28:0xD2]  # any value is a colour
        for name in ("lights_on", "brightness", "typing_effect", "wave_effect", "effect_speed", "mask", "swaps",
                     "six_key", "fast_release", "fn_on_left_alt", "usb3_brightness", "esc_is_tilde"):
            setattr(new, name, getattr(other, name))
        known = other.mode in (MODE_WAVE, MODE_CUSTOM) or other.mode == MODE_MASK and other.mask
        new.mode = other.mode if known else MODE_CUSTOM
        return new

    def cleaned(self):
        """The same settings with anything out of range corrected. Only this form is ever written."""
        return self.with_choices_of(self)

    # lighting
    @property
    def lights_on(self):
        return not self.raw[0x0A] & LIGHTS_OFF

    @lights_on.setter
    def lights_on(self, on):
        self.raw[0x0A] = self.raw[0x0A] & 0x7F | (0 if on else LIGHTS_OFF)

    @property
    def mode(self):
        return self.raw[0x0A] & 0x7F

    @mode.setter
    def mode(self, mode):
        if mode not in (MODE_WAVE, MODE_CUSTOM, MODE_MASK):
            raise ValueError("unsupported lighting mode")
        if mode == MODE_MASK and not self.mask:
            raise ValueError("choose at least one key for the key mask first")
        self.raw[0x0A] = self.raw[0x0A] & LIGHTS_OFF | mode

    @property
    def brightness(self):
        """0-8; the keyboard stores it in steps of 4."""
        return min(self.raw[0xD2] // 4, 8)

    @brightness.setter
    def brightness(self, level):
        if not 0 <= level <= 8:
            raise ValueError("brightness must be 0-8")
        self.raw[0xD2] = int(level) * 4

    @property
    def effect_speed(self):
        """0-7, higher is faster. The keyboard stores a delay, so its number runs the other way."""
        return max(0, 7 - self.raw[0x113])

    @effect_speed.setter
    def effect_speed(self, speed):
        if not 0 <= speed <= 7:
            raise ValueError("effect speed must be 0-7")
        self.raw[0x113] = 7 - int(speed)

    # colours
    def _get_cell(self, row, col):
        return int.from_bytes(self.raw[(o := 0x28 + (row * COLS + col) * 2):o + 2], "little")

    def key_colour(self, key):
        return rgb_from_565(self._get_cell(*key.cell))

    def set_colours(self, colours):
        """colours: {Key: (r, g, b)}"""
        for r in range(ROWS):
            for c in range(COLS):
                rgb = colours.get(CELL_OWNER[r, c])
                if rgb is not None:
                    o = 0x28 + (r * COLS + c) * 2
                    self.raw[o:o + 2] = rgb_to_565(rgb).to_bytes(2, "little")

    # keys
    @property
    def mask(self):
        return [k for k in bitmap_to_keys(self.raw[0x10:0x20]) if k.name != "Fn"]

    @mask.setter
    def mask(self, keys):
        keys = list(keys)
        if keys:  # Fn always stays usable, so the mask can be turned off from the keyboard
            keys.append(next(k for k in KEYS if k.name == "Fn"))
        self.raw[0x10:0x20] = keys_to_bitmap(keys)

    def _flag(offset, on, off=0):
        def put(self, value):
            self.raw[offset] = on if value else off
        return property(lambda self: self.raw[offset] == on, put)

    six_key = _flag(0x22, 1)          # Fn + Del
    fast_release = _flag(0x112, 2, 4)  # Fn + R / Fn + T
    fn_on_left_alt = _flag(0x114, 1)  # Fn + left Alt, 5 s
    usb3_brightness = _flag(0x115, 1)  # Fn + right Ctrl, 2 s
    esc_is_tilde = _flag(0x116, 1)    # Fn + AltGr, 5 s
    del _flag

    @property
    def swaps(self):
        out = []
        for i in range(min(self.raw[0xD3], MAX_SWAPS)):
            ba, ca, bb, cb = self.raw[0xD4 + i * 4:0xD8 + i * 4]
            a, b = BY_MATRIX.get((ba, ca)), BY_MATRIX.get((bb, cb))
            if a and b:
                out.append((a, b))
        return out

    @swaps.setter
    def swaps(self, pairs):
        packed = pack_swaps(pairs)
        self.raw[0xD3] = len(pairs)
        self.raw[0xD4:0x110] = packed.ljust(60, b"\0")


def pack_swaps(pairs):
    if len(pairs) > MAX_SWAPS:
        raise ValueError(f"the keyboard holds at most {MAX_SWAPS} swaps")
    used = [k for p in pairs for k in p]
    if len(set(used)) != len(used):
        raise ValueError("each key can only be in one swap")
    if any(k.name == "Fn" for k in used):
        raise ValueError("Fn can't be swapped")
    return b"".join(bytes([a.bit, a.col, b.bit, b.col]) for a, b in pairs)
