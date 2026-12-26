"""A simulated K5 that follows the firmware's own command handling."""
from k5studio.hidio import DeviceError
from k5studio.protocol import PAGE
from k5studio.settings import Settings


class FakeK5:
    def __init__(self, settings_page, version=(1, 0, 5), layout=0x68):
        self.flash = bytearray(b"\xff" * 0x20000)
        self.flash[0x1F000:0x1F800] = settings_page
        self.version, self.replies, self.log = version, [], []
        self.layout, self.fail_writes = layout, 0
        self.away = 0          # presence checks left until it is back after a restart
        self.dropped = False
        self.watchdog = True
        self.boot()

    def boot(self):
        if self.flash[0x1F200:0x1F20A] != b"COFSIDE000":  # factory settings, saved at once
            self.flash[0x1F200:0x1F318] = bytes(Settings.example())
        self.ram = bytearray(self.flash[0x1F200:0x1F318])

    def close(self):
        pass

    def read(self, timeout_ms=0):
        if self.dropped:
            self.dropped = False
            raise DeviceError("USB transfer failed (Windows error 1167)")
        return self.replies.pop(0) if self.replies else None

    def present(self):
        self.away = max(0, self.away - 1)
        return not self.away

    def write(self, p):
        p = bytes(p).ljust(64, b"\0")
        self.log.append(p)
        u32 = lambda o: int.from_bytes(p[o:o + 4], "little")
        out = bytearray(64)
        if p[0] == 1:
            out[0] = self.ram[0xD3]
            out[1:1 + out[0] * 4] = self.ram[0xD4:0xD4 + out[0] * 4]
        elif p[0] == 2:
            self.ram[0xD3] = p[1]
            self.ram[0xD4:0xD4 + p[1] * 4] = p[2:2 + p[1] * 4]
            self.flash[0x1F000:0x1F800] = b"\xff" * PAGE
            self.flash[0x1F200:0x1F318] = self.ram
            return
        elif p[0] == 5:
            out[0] = self.layout
        elif p[0] == 0xF0:
            out[:4] = bytes([0xF0, *self.version])
        elif p[0] == 0xF1:
            assert p[1] == 3
            a, n = u32(8), u32(4)
            if n >= 19 * PAGE and self.watchdog:  # restarts partway through, no reply
                self.flash[a:a + 15 * PAGE] = b"\xff" * (15 * PAGE)
                self.replies.clear()
                self.boot()
                self.away, self.dropped = 3, True
                return
            self.flash[a:a + n] = b"\xff" * n
            out[:2] = b"\xf1\x01"
        elif p[0] == 0xF2:
            a, n = u32(4), p[1]
            ok = not self.fail_writes
            if ok:
                for i in range(n):
                    self.flash[a + i] &= p[8 + i]  # flash can only clear bits
                ok = self.flash[a:a + n] == p[8:8 + n]
            else:
                self.fail_writes -= 1
            out[:2] = bytes([0xF2, ok])
        elif p[0] == 0xF3:
            a, n = u32(4), p[1]
            out[:2] = b"\xf3\x01"
            out[2:2 + n] = self.flash[a:a + n]
        elif p[0] == 0xEE:
            out[:] = p
        else:
            raise AssertionError(f"unexpected command {p[0]:02x}")
        self.replies.append(bytes(out))
