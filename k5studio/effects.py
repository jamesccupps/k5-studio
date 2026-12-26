"""The keyboard's own light effects, for previews.

effects.bin was recorded by running the lighting code of firmware 1.05 in a small emulator
and noting what it sends to each light, at full brightness and with black key colours:
  waves   one sample per 12 ms at top speed (each slower speed step adds another 12 ms)
  typing  one frame per 36 ms, the keyboard's real refresh rate, for each key pressed
"""
import json
import zlib
from pathlib import Path

from .layout import KEYS

WAVES = ["Rainbow", "Waterfall", "Diagonal", "Sweep", "Pulse", "Snake", "Twinkle"]
TYPING = ["Flash", "Glow", "Spark", "Ripple", "Row", "Slash", "Off"]
OFF = 6
WAVE_MS, FRAME_MS = 12, 36
_SIZE = len(KEYS) * 3
_data = None


def _load():
    global _data
    if _data is None:
        raw = zlib.decompress((Path(__file__).parent / "effects.bin").read_bytes())
        n = int.from_bytes(raw[:4], "little")
        head = json.loads(raw[4:4 + n])
        if head["keys"] != [k.name for k in KEYS]:
            raise ValueError("effects.bin was recorded for another key layout")
        _data = head, memoryview(raw)[4 + n:]
    return _data


def _frame(offset):
    b = _data[1][offset:offset + _SIZE]
    return {k: (b[i], b[i + 1], b[i + 2]) for k, i in zip(KEYS, range(0, _SIZE, 3))}


def wave(n, ms, speed=7):
    """{key: rgb} for wave n (0-6), `ms` after it started, at speed 0-7."""
    start, count = _load()[0]["waves"][n]
    return _frame(start + int(ms / (WAVE_MS * (8 - speed))) % count * _SIZE)


def typing(n, key, ms):
    """The light effect n (0-5) adds `ms` after `key` was pressed; None once it's over."""
    start, count = _load()[0]["typing"][n]
    i = int(ms // FRAME_MS)
    if n == OFF or i >= count:
        return None
    return _frame(start + (KEYS.index(key) * count + i) * _SIZE)


def add(base, extra):
    return {k: tuple(min(255, a + b) for a, b in zip(base[k], extra[k])) for k in base}


def dim(colours, brightness):
    """Rough on-screen look of brightness 0-8 (eyes see half the light as well over half as bright)."""
    f = (brightness / 8) ** .6
    return {k: tuple(round(c * f) for c in rgb) for k, rgb in colours.items()}
