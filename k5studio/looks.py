"""One-click colour themes and key groups."""
from .layout import BY_NAME, KEYS, WIDTH


def _hex(c):
    return tuple(bytes.fromhex(c))


THEMES = {
    "Rainbow": ["ff0000", "ff9000", "f0ff00", "00ff00", "00ffff", "0040ff", "c000ff"],
    "Fire": ["ff0000", "ff3000", "ff8000", "ffc000"],
    "Ocean": ["0010ff", "0080ff", "00ffff", "00ffa0"],
    "Sunset": ["ff6000", "ff0040", "ff00a0", "6000ff"],
    "Forest": ["004000", "00ff00", "80ff00", "00ff80"],
    "Candy": ["ff00a0", "ff80ff", "00ffff"],
    "Ice": ["ffffff", "80e0ff", "0080ff"],
}
GROUPS = {
    "WASD": list("WASD"),
    "Letters": list("QWERTYUIOPASDFGHJKLZXCVBNM"),
    "Numbers": list("1234567890"),
    "Arrows": ["Up", "Down", "Left", "Right"],
    "Modifiers": ["Tab", "Caps", "LShift", "LCtrl", "LWin", "LAlt", "AltGr", "Fn", "RCtrl", "RShift"],
}


def group(name):
    return [BY_NAME[n] for n in GROUPS[name]]


def gradient(stops, keys=KEYS):
    """{key: rgb} blending the stops from left to right, with a slight slant."""
    stops = [_hex(s) for s in stops]
    spot = {k: k.x + k.w / 2 + k.y * .5 for k in keys}
    lo, hi = min(spot.values()), max(spot.values())
    out = {}
    for k, at in spot.items():
        t = (at - lo) / ((hi - lo) or WIDTH) * (len(stops) - 1)
        i = min(int(t), len(stops) - 2)
        out[k] = tuple(round(a + (b - a) * (t - i)) for a, b in zip(stops[i], stops[i + 1]))
    return out
