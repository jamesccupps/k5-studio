import unittest

from k5studio import effects, macros
from k5studio.hidio import DeviceError
from k5studio.layout import BY_NAME, FN, KEYS
from k5studio.protocol import Keyboard, check_packet
from k5studio.settings import MODE_CUSTOM, MODE_MASK, MODE_WAVE, Settings
from tests.fake import FakeK5

# The block read from the real keyboard before anything was changed.
BLOCK = (b"COFSIDE000" + bytes([0x82, 3, 0, 0, 7, 0]) + bytes(16) + bytes([0, 1, 0, 0, 15, 0, 2, 0xFF])
         + b"\x86\x01" * 85 + b"\x04" + bytes(0x111 - 0xD3) + bytes([0xFF, 4, 1, 0, 1, 0, 0xFF]))
PAGE = b"\xff" * 0x200 + BLOCK + b"\xff" * (0x800 - 0x318)
u32 = lambda v: v.to_bytes(4, "little")


class Gate(unittest.TestCase):
    def refused(self, *parts):
        with self.assertRaises(PermissionError):
            check_packet(b"".join(parts))

    def test_dangerous_commands_refused(self):
        self.refused(b"\xf4\x01")                                      # reboot to updater
        self.refused(b"\xf4\x00")
        for kind in range(256):                                        # every other erase type
            if kind != 3:
                self.refused(bytes([0xF1, kind, 0, 0]), u32(0x800), u32(0x1F000))
        self.refused(b"\xf1\x03\0\0", u32(0), u32(0x1F000))            # size 0 means "everything"
        self.refused(b"\xf1\x03\0\0", u32(0x800), u32(0))              # firmware
        self.refused(b"\xf1\x03\0\0", u32(0x1000), u32(0x1F000))       # runs past the page
        self.refused(b"\xf1\x03\0\0", u32(0x800), u32(0x1F200))        # not page aligned
        self.refused(b"\xf1\x03\0\0", u32(0x800), u32(0x100000))       # bootloader
        self.refused(b"\xf1\x03\0\0", u32(0x800), u32(0x300000))       # chip configuration
        self.refused(b"\xf2\x04\0\0", u32(0xFFFC), b"abcd")
        self.refused(b"\xf2\x08\0\0", u32(0x1F7FC), b"abcdefgh")
        self.refused(b"\xf2\x04\0\0", u32(0x300000), b"abcd")
        for cmd in set(range(256)) - {1, 5, 0xEE, 0xF0}:
            self.refused(bytes([cmd]).ljust(64, b"\0"))


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.s = Settings(BLOCK)

    def test_reads_real_block(self):
        s = self.s
        self.assertEqual((s.lights_on, s.mode, s.brightness, s.typing_effect, s.wave_effect, s.effect_speed),
                         (False, MODE_CUSTOM, 1, 3, 2, 6))
        self.assertEqual((s.six_key, s.fast_release, s.usb3_brightness, s.esc_is_tilde, s.fn_on_left_alt),
                         (False, False, True, False, False))
        self.assertEqual((s.swaps, s.mask), ([], []))

    def test_changes_touch_only_their_bytes(self):
        self.s.lights_on, self.s.mode, self.s.brightness = True, MODE_WAVE, 8
        diff = [i for i in range(len(BLOCK)) if self.s.raw[i] != BLOCK[i]]
        self.assertEqual(diff, [0x0A, 0xD2])
        self.assertEqual((self.s.raw[0x0A], self.s.raw[0xD2]), (1, 0x20))

    def test_speed_runs_the_way_the_keycaps_say(self):
        self.s.effect_speed = 7  # fastest: E-SPEED + lowers the stored delay
        self.assertEqual(self.s.raw[0x113], 0)
        self.s.effect_speed = 0
        self.assertEqual(self.s.raw[0x113], 7)

    def test_every_fn_label_is_a_real_key(self):
        self.assertFalse(set(FN) - set(BY_NAME))
        self.assertEqual({k.name for k in KEYS} - set(FN), {"\\", "Space"})  # the two keys with blank fronts

    def test_colours(self):
        colours = {k: (255, 0, 0) for k in KEYS}
        colours[BY_NAME["A"]] = (0, 0, 255)
        self.s.set_colours(colours)
        self.assertEqual(self.s.key_colour(BY_NAME["A"]), (0, 0, 255))
        self.assertEqual(self.s.key_colour(BY_NAME["Space"]), (255, 0, 0))

    def test_mask_keeps_fn(self):
        with self.assertRaises(ValueError):
            self.s.mode = MODE_MASK
        self.s.mask = [BY_NAME["W"]]
        self.s.mode = MODE_MASK
        fn = BY_NAME["Fn"]
        self.assertTrue(self.s.raw[0x10 + fn.col] >> fn.bit & 1)
        self.assertEqual(self.s.mask, [BY_NAME["W"]])

    def test_swaps(self):
        a, b, c = (BY_NAME[n] for n in ("Caps", "LCtrl", "Fn"))
        self.s.swaps = [(a, b)]
        self.assertEqual(self.s.swaps, [(a, b)])
        for bad in ([(a, b), (b, a)], [(a, c)], [(a, a)]):
            with self.assertRaises(ValueError):
                self.s.swaps = bad

    def test_rejects_foreign_data(self):
        with self.assertRaises(ValueError):
            Settings(b"\xff" * 0x118)


class EffectTests(unittest.TestCase):
    BLACK = (0, 0, 0)

    def test_waves(self):
        for n in range(7):
            frames = [effects.wave(n, ms) for ms in range(0, 2300, 100)]
            self.assertGreater(len({tuple(f.values()) for f in frames}), 10)
        self.assertEqual(effects.wave(0, 480, 7), effects.wave(0, 960, 6))      # half the speed
        for n in range(4):                                                     # these loop without a jump
            self.assertEqual(effects.wave(n, 0), effects.wave(n, 192 * 12))

    def test_typing(self):
        for n in range(6):
            for k in KEYS:
                self.assertTrue(any(effects.typing(n, k, 40)[k]), (n, k))
                self.assertIsNone(effects.typing(n, k, 5000))
        ripple = effects.typing(3, BY_NAME["H"], 80)
        self.assertGreater(sum(c != self.BLACK for c in ripple.values()), 5)

    def test_mixing(self):
        base = dict.fromkeys(KEYS, (200, 0, 10))
        self.assertEqual(effects.add(base, base)[KEYS[0]], (255, 0, 20))
        self.assertEqual(effects.dim(base, 8), base)
        self.assertEqual(effects.dim(base, 0)[KEYS[0]], self.BLACK)


class DeviceTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeK5(PAGE)
        self.k = Keyboard(self.fake)

    def test_save_applies_after_replug(self):
        s = self.k.read_settings()
        s.lights_on, s.brightness = True, 6
        self.k.save_settings(s)
        self.assertEqual(bytes(self.fake.ram), BLOCK)
        self.fake.boot()
        self.assertEqual(bytes(self.fake.ram), bytes(s))
        self.assertFalse(self.fake.flash[:0x1F000].strip(b"\xff"))

    def test_marker_written_last(self):
        self.k.save_settings(self.k.read_settings())
        writes = [int.from_bytes(p[4:8], "little") for p in self.fake.log if p[0] == 0xF2]
        self.assertEqual(writes[-1], 0x1F200)

    def test_retries_then_restores(self):
        s = self.k.read_settings()
        s.brightness = 8
        self.fake.fail_writes = 1
        self.k.save_settings(s)
        self.assertEqual(self.k.read_settings(), s)
        t = s.copy()
        t.brightness = 2
        self.fake.fail_writes = 2
        with self.assertRaises(DeviceError):
            self.k.save_settings(t)
        self.assertEqual(self.k.read_settings(), s)

    def test_unknown_firmware_blocks_saving(self):
        self.fake.version = (1, 0, 6)
        for save in (lambda: self.k.save_settings(Settings(BLOCK)), lambda: self.k.save_macro(0, []),
                     lambda: self.k.set_swaps_live([])):
            with self.assertRaises(DeviceError):
                save()
        self.assertFalse([p for p in self.fake.log if p[0] in (2, 0xF1, 0xF2)])

    def test_other_layouts_block_saving(self):
        for layout in (0x69, 0x6A, 0):
            self.fake.layout = layout
            for save in (lambda: self.k.save_settings(Settings(BLOCK)), lambda: self.k.save_macro(0, []),
                         lambda: self.k.set_swaps_live([]), lambda: self.k.restart(self.k.restart_plan())):
                with self.assertRaisesRegex(DeviceError, "layout"):
                    save()
        self.assertFalse([p for p in self.fake.log if p[0] in (2, 0xF1, 0xF2)])

    def test_live_swaps(self):
        pairs = [(BY_NAME["Caps"], BY_NAME["LCtrl"])]
        self.k.set_swaps_live(pairs)
        self.assertEqual(self.k.read_settings().swaps, pairs)

    def test_macro_round_trip(self):
        steps = macros.text_to_steps("Hi there!\n")
        self.k.save_macro(4, steps)
        back, speed = self.k.read_macro(4)
        held = lambda st: [(d, {k.name for k in keys}) for d, keys in st]  # order within a step means nothing
        self.assertEqual((held(back), speed), (held(steps), 10))
        self.assertEqual(self.k.read_macro(3), ([], 10))
        self.k.save_macro(4, [])
        self.assertEqual(self.k.read_macro(4), ([], 10))

    def test_longest_macro_fits(self):
        steps = [(1, [BY_NAME["A"]])] * (macros.MAX_STEPS - 1) + [(1, [])]
        self.k.save_macro(4, steps)
        self.assertEqual(self.k.read_macro(4)[0], steps)
        with self.assertRaises(ValueError):
            self.k.save_macro(4, steps * 2)


if __name__ == "__main__":
    unittest.main()
