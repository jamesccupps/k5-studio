import tempfile
import unittest
from pathlib import Path
from unittest import mock

from k5studio import gui, looks, macros
from k5studio.layout import BY_NAME, KEYS
from k5studio.protocol import Keyboard
from k5studio.settings import MODE_CUSTOM, MODE_WAVE, Settings
from tests.fake import FakeK5
from tests.test_k5 import BLOCK, PAGE


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        self.patches = [mock.patch.object(gui, "PREFS", d / "p.json"), mock.patch.object(gui, "BACKUPS", d / "b"),
                        mock.patch.object(gui, "STASH", d / "stash.json"),
                        mock.patch.object(gui, "messagebox"),
                        mock.patch.object(gui, "PROFILES", d / "profiles")]
        self.box = [p.start() for p in self.patches][3]
        self.box.askokcancel.return_value = True
        self.fake, self.here = FakeK5(PAGE), True
        self.app = gui.App(lambda: Keyboard(self.fake), lambda: self.here and self.fake.present())
        self.app.update()

    def tearDown(self):
        self.app.destroy()
        for p in self.patches:
            p.stop()
        self.dir.cleanup()

    def wait(self):
        for _ in range(4):
            self.app._poll()

    def replug(self):
        self.here = False
        self.app._poll()
        self.fake.boot()
        self.here = True
        self.app._poll()

    def test_opening_changes_nothing(self):
        self.assertEqual(self.app.edit, self.app.stored)
        self.assertFalse([p for p in self.fake.log if p[0] in (2, 0xF1, 0xF2)])

    def change(self, bright=8):
        a = self.app
        a.v_on.set(True); a.v_bright.set(bright); a.v_mode.set(MODE_WAVE); a.v_wave.set(4); a._changed()
        a.save()
        return a

    def in_use(self):
        s = Settings(bytes(self.fake.ram))
        return s.lights_on, s.brightness, s.mode, s.wave_effect

    def macros_on_keyboard(self):
        with Keyboard(self.fake) as k:
            return [macros.describe(k.read_macro(i)[0]) for i in range(5)]

    def store(self, slots):
        with Keyboard(self.fake) as k:
            for i in slots:
                k.save_macro(i, macros.text_to_steps("abc"))

    def test_save_applies_by_itself(self):
        a = self.change()
        self.assertIn("restarting", a.message.cget("text"))
        self.wait()
        self.assertEqual(self.in_use(), (True, 8, MODE_WAVE, 4))
        self.assertFalse(a.pending or a.message.cget("text"))
        self.assertTrue(a.connected)
        self.assertEqual(a.edit, a.stored)

    def test_every_setting_applies(self):
        a = self.app
        for v in a.v_flags.values():
            v.set(True)
        a._changed()
        a.view.select([BY_NAME["W"]]); a._set_mask(); a.v_mode.set(5); a._changed()
        want = bytes(a.edit)
        a.save(); self.wait()
        self.assertEqual(bytes(self.fake.ram), want)

    def test_macros_survive_restart(self):
        for slots in ([0], [4], [0, 4], [2], [1, 3], range(5)):
            with self.subTest(slots=list(slots)):
                self.store(slots)
                before = self.macros_on_keyboard()
                self.change(bright=1 + len(before[2]) % 3 + len(slots)); self.wait()
                self.assertEqual(self.macros_on_keyboard(), before)
                self.assertFalse(gui.STASH.exists())
                with Keyboard(self.fake) as k:
                    for i in range(5):
                        k.save_macro(i, [])

    def test_macros_come_back_after_closing_the_app_midway(self):
        self.store(range(5))
        before = self.macros_on_keyboard()
        self.change()
        self.assertNotEqual(self.macros_on_keyboard(), before)
        self.app.destroy()
        self.fake.away = 0
        self.app = gui.App(lambda: Keyboard(self.fake), lambda: True)
        self.assertEqual(self.macros_on_keyboard(), before)

    def test_no_restart_asks_for_replug_and_keeps_macros(self):
        self.fake.watchdog = False
        self.store(range(5))
        before = self.macros_on_keyboard()
        a = self.change()
        self.assertIn("Unplug", a.message.cget("text"))
        self.assertEqual(self.macros_on_keyboard(), before)
        self.replug()
        self.assertEqual(self.in_use(), (True, 8, MODE_WAVE, 4))
        self.assertFalse(a.pending)

    def test_paint(self):
        a = self.app
        a.view.select([BY_NAME["W"]])
        a._paint((255, 0, 0))
        self.assertEqual(a.edit.key_colour(BY_NAME["W"]), (255, 0, 0))
        self.assertEqual((a.edit.mode, a.edit.lights_on), (MODE_CUSTOM, True))

    def test_swap_needs_no_restart(self):
        a = self.app
        a.view.select([BY_NAME["Caps"], BY_NAME["LCtrl"]]); a._add_swap(); a.save()
        self.assertFalse(a.pending)
        self.assertEqual(self.fake.ram[0xD3], 1)

    def test_other_layout_is_explained_and_never_written(self):
        gui.BACKUPS.mkdir()
        gui.STASH.write_text('{"0": "4d4143524f"}')  # must not be "restored" onto it either
        self.fake.layout = 0x69
        self.replug()
        a = self.app
        a.v_bright.set(8); a._changed()
        self.assertIn("European", a.message.cget("text"))
        self.assertEqual((a.save_btn["state"], a.macro_save["state"]), ("disabled", "disabled"))
        a.save(); a.use_profile()
        self.assertFalse([p for p in self.fake.log if p[0] in (2, 0xF1, 0xF2)])

    def test_previews(self):
        a = self.app
        a.v_on.set(True); a.v_bright.set(8); a.v_mode.set(MODE_WAVE); a._changed()
        for w in range(7):
            a.v_wave.set(w); a._changed(); a._tick(); a._draw_tiles(a.edit)
        a.v_mode.set(MODE_CUSTOM); a.edit.set_colours({k: (0, 0, 0) for k in KEYS}); a.v_typing.set(3); a._changed()
        h = BY_NAME["H"]
        a._hit(h)
        self.assertTrue(any(a._light(a.edit)[h]))
        a._hits = [(h, 0)]
        self.assertFalse(any(a._light(a.edit)[h]))
        self.assertEqual(a._hits, [])
        a.v_typing.set(6); a._changed(); a._hit(h)
        self.assertFalse(any(a._light(a.edit)[h]))
        self.assertFalse([p for p in self.fake.log if p[0] in (2, 0xF1, 0xF2)])

    def test_macro_preview(self):
        a = self.app
        a.go("Macros"); a._set_macro([(10, [BY_NAME["Q"]]), (5000, [])]); a._play_macro()
        a._play = (a._play[0] - 1, a._play[1]); a._step_macro()
        self.assertEqual(a.view._colours, {BY_NAME["Q"]: (76, 195, 138)})
        a._play = (a._play[0] - 10, a._play[1]); a._step_macro()
        self.assertIsNone(a._play)

    def test_themes(self):
        a = self.app
        a._theme("Rainbow")
        self.assertEqual(a.edit.key_colour(BY_NAME["LCtrl"])[0], 255)
        self.assertGreater(len({a.edit.key_colour(k) for k in KEYS}), 20)
        self.assertEqual((a.edit.mode, a.edit.lights_on), (MODE_CUSTOM, True))
        before = a.edit.key_colour(BY_NAME["P"])
        for name in looks.THEMES:
            a.view.select(looks.group("WASD")); a._theme(name)
        self.assertEqual(a.edit.key_colour(BY_NAME["P"]), before)
        for g in looks.GROUPS:
            self.assertTrue(looks.group(g))

    def test_profiles(self):
        a = self.app
        a._theme("Fire")
        fire = a.edit.copy()
        with mock.patch.object(gui, "simpledialog") as ask:
            ask.askstring.return_value = ' My: "fire"? '
            a.save_profile()
            a.undo(); a.go("Profiles")
            self.assertEqual([p.stem for p in gui.PROFILES.iterdir()], ["My fire"])
            ask.askstring.return_value = "..\\..\\"
            a.save_profile()
            self.assertEqual(len(list(gui.PROFILES.iterdir())), 1)
        self.store([2])
        a.profile_list.selection_set(0); a._preview_profile()
        self.assertEqual(a.preview, fire)
        self.assertFalse(a._dirty())
        a.use_profile(); self.wait()
        self.assertEqual(bytes(self.fake.ram), bytes(fire))
        self.assertEqual(self.macros_on_keyboard()[2], "A B C")
        a.delete_profile()
        self.assertFalse(list(gui.PROFILES.iterdir()))

    def test_broken_profile_cannot_be_used(self):
        gui.PROFILES.mkdir()
        (gui.PROFILES / "bad.json").write_text("{}")
        a = self.app
        a.go("Profiles"); a.profile_list.selection_set(0); a._preview_profile()
        self.assertEqual(a.use_btn["state"], "disabled")
        a.use_profile()
        self.assertFalse(a.pending)

    def test_pages_and_macro_keys(self):
        a = self.app
        for page in a.PAGES:
            a.go(page); a.update()
        a.go("Macros"); a._click_macro_key(BY_NAME["."])
        self.assertEqual(a._slot(), 3)
        a._click_macro_key(BY_NAME["Q"])
        self.assertEqual(a._slot(), 3)

    def test_closing_with_unsaved_changes_asks(self):
        a = self.app
        a.v_bright.set(5); a._changed()
        self.box.askokcancel.return_value = False
        a.close()
        self.assertTrue(a.winfo_exists())

    def test_old_backups_are_trimmed(self):
        gui.BACKUPS.mkdir()
        for i in range(40):
            (gui.BACKUPS / f"before-save-2020{i:04}.bin").write_bytes(b"x")
        (gui.BACKUPS / "settings-page-1F000-original.bin").write_bytes(b"keep")
        self.change()
        self.assertEqual(len(list(gui.BACKUPS.glob("before-save-*"))), gui.KEEP_BACKUPS)
        self.assertTrue((gui.BACKUPS / "settings-page-1F000-original.bin").exists())

    def test_mask_needs_keys(self):
        a = self.app
        a.v_mode.set(5); a._changed()
        self.assertEqual(a.edit.mode, MODE_CUSTOM)
        a.view.select([BY_NAME["W"]]); a._set_mask(); a.v_mode.set(5); a._changed()
        self.assertEqual(a.edit.mode, 5)
        a._set_mask()
        self.assertEqual(a.edit.mode, MODE_CUSTOM)

    def test_macro(self):
        a = self.app
        a.macro_list.selection_clear(0, "end"); a.macro_list.selection_set(2)
        a.v_text.set("Hello"); a._macro_text(); a._save_macro()
        with Keyboard(self.fake) as k:
            self.assertEqual(macros.describe(k.read_macro(2)[0]), "LShift H E L L O")
        self.assertEqual(a.macro_edit, a.macro_stored)

    def test_backup_round_trip(self):
        a, path = self.app, str(Path(self.dir.name) / "x.json")
        a.view.select(KEYS); a._paint((0, 255, 0)); a._set_macro(macros.text_to_steps("ok"))
        want = a.edit.copy(), [macros.encode(*m) for m in a.macro_edit]
        with mock.patch.object(gui, "filedialog") as fd:
            fd.asksaveasfilename.return_value = fd.askopenfilename.return_value = path
            a._export(); a.undo(); a._set_macro([]); a._import()
        self.assertEqual((a.edit, [macros.encode(*m) for m in a.macro_edit]), want)


if __name__ == "__main__":
    unittest.main()
