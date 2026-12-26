"""The K5's command set, worked out from firmware 1.05 (1.04 is the same).

check_packet() is the safety gate: every packet passes through it. The keyboard's
erase command can also wipe its firmware and bootloader, and F4 changes what the
chip boots from, so anything outside the settings page and macro area is refused.
"""
import time

from .hidio import Device, DeviceError
from .macros import BASE as MACRO_BASE, SLOT_SIZE, SLOTS, decode, encode
from .settings import SIZE, BlankSettings, Settings, pack_swaps

GET_SWAPS, SET_SWAPS, GET_LAYOUT, ECHO = 0x01, 0x02, 0x05, 0xEE
VERSION, ERASE, WRITE, READ = 0xF0, 0xF1, 0xF2, 0xF3

PAGE = 0x800
RESTART_PAGES = 22  # 0.6 s of erasing; the watchdog needs at most 0.51 s
CHUNK = 56
SETTINGS_PAGE, SETTINGS = 0x1F000, 0x1F200
MACRO_END = MACRO_BASE + SLOT_SIZE * SLOTS
WRITABLE = ((MACRO_BASE, MACRO_END), (SETTINGS_PAGE, SETTINGS_PAGE + PAGE))
FLASH_END = 0x20000
KNOWN_FIRMWARE = ((1, 0, 4), (1, 0, 5))
LAYOUTS = {0x68: "US (ANSI)", 0x69: "European (ISO)"}
US = 0x68


def _inside(lo, size, regions):
    return size > 0 and any(a <= lo and lo + size <= b for a, b in regions)


def check_packet(p):
    """Raise PermissionError unless this exact packet is known to be safe."""
    u32 = lambda o: int.from_bytes(p[o:o + 4], "little")
    cmd = p[0]
    if cmd in (GET_SWAPS, GET_LAYOUT, ECHO, VERSION):
        return
    if cmd == SET_SWAPS and p[1] <= 15 and len(p) == 2 + p[1] * 4:
        return
    if cmd == READ and len(p) == 8 and p[1] <= CHUNK and p[2] == 3 and _inside(u32(4), p[1], ((0, FLASH_END),)):
        return
    if (cmd == ERASE and len(p) == 12 and p[1] == 3 and u32(4) % PAGE == 0 and u32(8) % PAGE == 0
            and _inside(u32(8), u32(4), WRITABLE)):
        return
    if (cmd == WRITE and p[1] <= CHUNK and p[1] % 4 == 0 and len(p) == 8 + p[1] and p[2] == 0
            and u32(4) % 4 == 0 and _inside(u32(4), p[1], WRITABLE)):
        return
    raise PermissionError(f"refused unsafe command {bytes(p[:12]).hex(' ')}")


class Keyboard:
    def __init__(self, device=None):
        self.dev = device or Device()

    def close(self):
        self.dev.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _send(self, packet):
        check_packet(packet)
        self.dev.write(packet)

    def _ask(self, packet, timeout_ms=1500):
        while self.dev.read(timeout_ms=2) is not None:
            pass  # drop stale replies
        self._send(packet)
        reply = self.dev.read(timeout_ms=timeout_ms)
        if reply is None:
            raise DeviceError("The keyboard didn't answer. Unplug it, plug it back in and try again.")
        return reply

    # information
    def version(self):
        r = self._ask(bytes([VERSION]))
        if r[0] != VERSION:
            raise DeviceError("The keyboard gave an unexpected answer.")
        return tuple(r[1:4])

    # flash
    def read_flash(self, addr, length):
        out = b""
        while len(out) < length:
            n = min(CHUNK, (length - len(out) + 3) & ~3)
            r = self._ask(bytes([READ, n, 3, 0]) + (addr + len(out)).to_bytes(4, "little"))
            if r[0] != READ or r[1] != 1:
                raise DeviceError(f"Reading the keyboard failed at 0x{addr + len(out):05X}.")
            out += r[2:2 + n]
        return out[:length]

    @staticmethod
    def _erase_packet(addr, size=PAGE):
        return bytes([ERASE, 3, 0, 0]) + size.to_bytes(4, "little") + addr.to_bytes(4, "little")

    def _erase(self, addr, size):
        # A page at a time: the keyboard's watchdog isn't fed during an erase.
        for a in range(addr, addr + size, PAGE):
            r = self._ask(self._erase_packet(a), 5000)
            if r[0] != ERASE or r[1] != 1:
                raise DeviceError("The keyboard couldn't clear its memory.")

    def _write(self, addr, data):
        data = data.ljust((len(data) + 3) & ~3, b"\xff")
        # First chunk last: it holds the marker, so a half-finished save reads as "empty".
        for off in list(range(CHUNK, len(data), CHUNK)) + [0]:
            part = data[off:off + CHUNK]
            r = self._ask(bytes([WRITE, len(part), 0, 0]) + (addr + off).to_bytes(4, "little") + part)
            if r[0] != WRITE or r[1] != 1:
                raise DeviceError("The keyboard couldn't save the data.")

    def layout(self):
        return self._ask(bytes([GET_LAYOUT]))[0]

    def why_unsupported(self):
        """Why saving isn't safe on this keyboard, or None if it is."""
        v = self.version()
        if v not in KNOWN_FIRMWARE:
            return f"Firmware {v[0]}.{v[1]}{v[2]} hasn't been checked, so saving is turned off."
        layout = self.layout()
        if layout != US:  # keys, colours and swaps are stored by position, which differs per layout
            return f"This keyboard has a {LAYOUTS.get(layout, 'different')} layout. Only US is supported, so saving is off."
        return None

    def _must_be_supported(self):
        if reason := self.why_unsupported():
            raise DeviceError(reason)

    # restart
    def restart_plan(self):
        """(address, size, slots whose macros it clears) for restart()."""
        used = {}  # page number -> slot
        for slot in range(SLOTS):
            for off in range(0, len(self.read_macro_raw(slot)), PAGE):
                used[(slot * SLOT_SIZE + off) // PAGE] = slot
        total = (MACRO_END - MACRO_BASE) // PAGE
        for first in range(total - RESTART_PAGES, -1, -1):
            if not used.keys() & set(range(first, first + RESTART_PAGES)):
                return MACRO_BASE + first * PAGE, RESTART_PAGES * PAGE, []
        return MACRO_BASE, total * PAGE, sorted(set(used.values()))

    def restart(self, plan, expected):
        """Make the keyboard restart so it loads its saved settings, which must be `expected`. True if it did.

        The firmware must check in with its watchdog about every 0.4 s, but doesn't while
        erasing. Erasing enough macro pages in one go (27 ms each) therefore ends in a clean
        chip restart, the same as plugging it in. It drops off USB for about 1.5 s.
        The caller must put back the macros of any slot the plan lists.
        """
        addr, size, _ = plan
        self._must_be_supported()
        if self.read_settings() != expected:
            raise DeviceError("The keyboard's settings changed while saving, probably from an Fn shortcut. Save again.")
        self._send(self._erase_packet(addr, size))
        try:
            return self.dev.read(timeout_ms=2500) is None
        except DeviceError:
            return True  # it dropped off mid-command, as intended

    # settings
    def read_settings(self):
        return Settings(self.read_flash(SETTINGS, SIZE))

    def save_settings(self, settings):
        """Store settings. The keyboard loads them when it next starts."""
        if settings != settings.cleaned():
            raise ValueError("these settings have values the keyboard doesn't use")
        self._must_be_supported()
        page = self.read_flash(SETTINGS_PAGE, PAGE)
        o = SETTINGS - SETTINGS_PAGE
        if page[:o].strip(b"\xff") or page[o + SIZE:].strip(b"\xff"):
            raise DeviceError("The keyboard's settings area holds something unexpected, so nothing was changed.")
        try:
            old = bytes(Settings(page[o:o + SIZE]))
        except BlankSettings:
            old = None  # an earlier save was cut short: this one repairs it
        for _ in range(3):
            if self._try_write_settings(bytes(settings)):
                return
        for _ in range(3):
            if old and self._try_write_settings(old):
                raise DeviceError("Saving failed. Your previous settings were put back.")
        raise DeviceError("Saving failed, and the keyboard's settings are now blank. Click Save to try again, or unplug "
                          "it and plug it back in to start from factory settings.")

    def _try_write_settings(self, data):
        try:
            self._erase(SETTINGS_PAGE, PAGE)
            self._write(SETTINGS, data)
            return self.read_flash(SETTINGS, SIZE) == data
        except DeviceError:
            time.sleep(0.2)
            return False

    def set_swaps_live(self, pairs):
        """Applies at once and is saved by the keyboard itself."""
        packed = pack_swaps(pairs)
        self._must_be_supported()
        self._send(bytes([SET_SWAPS, len(pairs)]) + packed)
        time.sleep(0.15)  # it writes its settings before it answers again
        r = self._ask(bytes([GET_SWAPS]))
        if r[0] != len(pairs) or r[1:1 + len(packed)] != packed:
            raise DeviceError("The keyboard didn't take the key swaps.")

    # macros
    def read_macro_raw(self, slot):
        """The stored bytes of a macro, or b"" for an empty slot."""
        base = MACRO_BASE + slot * SLOT_SIZE
        head = self.read_flash(base, 8)
        if head[:5] != b"MACRO":
            return b""
        return self.read_flash(base, min(SLOT_SIZE, 8 + int.from_bytes(head[5:7], "little") * 21 + 8))

    def read_macros_twice(self, slots):
        """{slot: bytes} of macros about to be cleared, so a misread can't become permanent."""
        first = {i: self.read_macro_raw(i) for i in slots}
        if first != {i: self.read_macro_raw(i) for i in slots}:
            raise DeviceError("The keyboard's macros couldn't be read reliably, so nothing was changed. Try again.")
        return first

    def read_macro(self, slot):
        return decode(self.read_macro_raw(slot))

    def save_macro(self, slot, steps, speed=10):
        """Applies at once: the keyboard reads macros from flash as it plays them."""
        self.write_macro_raw(slot, encode(steps, speed))

    def write_macro_raw(self, slot, data):
        if not 0 <= slot < SLOTS:
            raise ValueError("no such macro slot")
        if len(data) > SLOT_SIZE:
            raise ValueError("macro is too long")
        self._must_be_supported()
        base = MACRO_BASE + slot * SLOT_SIZE
        self._erase(base, SLOT_SIZE)
        self._write(base, data)
        if self.read_flash(base, len(data)) != data:
            raise DeviceError("The macro didn't save correctly. Try again.")
