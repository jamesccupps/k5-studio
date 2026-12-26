import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from k5studio import gui, looks, macros
from k5studio.hidio import DeviceError
from k5studio.layout import BY_NAME, KEYS
from k5studio.protocol import Keyboard
from k5studio.settings import MODE_CUSTOM, MODE_WAVE, Settings
from tests.fake import FakeK5
from tests.test_k5 import BLOCK, PAGE


OTHER = bytes(Settings.example())  # as saved to some other keyboard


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

    def test_macro_damaged_by_the_restart_is_rewritten(self):
        self.store([2, 4])
        before = self.macros_on_keyboard()
        self.change()
        self.fake.flash[0x16000 + 20:0x16000 + 40] = bytes(20)  # its marker survived, its contents didn't
        self.wait()
        self.assertEqual(self.macros_on_keyboard(), before)

    def test_unreadable_restore_file_does_not_block_connecting(self):
        gui.BACKUPS.mkdir()
        for text in ("[]", "{", '{"0": 5}', '{"x": "00"}', '{"9": "00"}'):
            gui.STASH.write_text(text)
            self.replug()
            self.assertTrue(self.app.connected, text)
            self.assertFalse(gui.STASH.exists())

    def test_reopening_keeps_a_macro_recorded_since(self):
        self.store([0])
        self.stash({0: "old"})
        self.replug()
        self.assertEqual(self.macros_on_keyboard()[0], "A B C")
        self.assertEqual(len(list(gui.STASH.parent.glob("unfinished-save-*"))), 1)  # the old one isn't thrown away

    def stash(self, texts, settings=BLOCK):
        gui.BACKUPS.mkdir(exist_ok=True)
        gui.STASH.write_text(json.dumps({"settings": settings.hex(), "macros": {
            str(i): macros.encode(macros.text_to_steps(t)).hex() for i, t in texts.items()}}))

    def test_another_keyboard_gets_macros_only_if_asked(self):
        self.stash({1: "mine"}, settings=OTHER)
        self.box.askyesno.return_value = False
        self.replug()
        self.assertEqual(self.macros_on_keyboard()[1], "")
        self.assertEqual(len(list(gui.STASH.parent.glob("unfinished-save-*"))), 1)
        self.stash({1: "mine"}, settings=OTHER)
        self.box.askyesno.return_value = True
        self.replug()
        self.assertEqual(self.macros_on_keyboard()[1], "M I N E")

    def test_closing_waits_until_macros_are_back(self):
        self.store(range(5))
        before = self.macros_on_keyboard()
        a = self.change()
        a.close()
        self.assertTrue(a.winfo_exists())
        self.assertIn("then closing", a.message.cget("text"))
        with mock.patch.object(a, "destroy") as destroy:
            self.wait()
            a.update()
            destroy.assert_called_once()
        self.assertEqual(self.macros_on_keyboard(), before)

    def test_closing_gives_up_with_a_warning(self):
        self.store(range(5))
        a = self.change()
        a.close()
        self.here = False
        a._closing = 1  # its time is up
        with mock.patch.object(a, "destroy") as destroy:
            a._poll(); a.update()
            destroy.assert_called_once()
        self.box.showwarning.assert_called_once()
        self.assertTrue(gui.STASH.exists())

    def test_waiting_macros_are_put_back_before_another_restart(self):
        self.stash({3: "keep", 4: "these"})
        self.change()  # needs no macros cleared by itself
        self.wait()
        self.assertEqual(self.macros_on_keyboard()[3:], ["K E E P", "T H E S E"])

    def test_cleared_macro_stays_cleared(self):
        self.store([2])
        self.stash({2: "abc"})
        a = self.app
        self.replug()
        a._click_macro_key(BY_NAME[","]); a._set_macro([]); a._save_macro()
        self.replug()
        self.assertEqual(self.macros_on_keyboard()[2], "")

    def test_interrupted_save_can_be_repaired(self):
        a = self.change(bright=5)
        self.wait()
        a.v_bright.set(3); a._changed(); a.save(); self.wait()  # so the newest backup has brightness 5
        a.destroy()
        self.fake.flash[0x1F000:0x1F800] = b"\xff" * 0x800
        self.app = a = gui.App(lambda: Keyboard(self.fake), lambda: self.here and self.fake.present())
        self.assertTrue(a.connected)
        self.assertIn("cut short", a.message.cget("text"))
        self.assertEqual((a.edit.brightness, a.save_btn["state"]), (5, "normal"))
        a.save(); self.wait()
        self.assertEqual(self.in_use()[1], 5)
        self.assertEqual(a.message.cget("text"), "")

    def test_unplugged_in_the_middle_of_a_save(self):
        self.store(range(5))
        macros_before = self.macros_on_keyboard()
        a, real = self.app, self.fake.write
        a.v_on.set(True); a.v_bright.set(6); a._changed()

        def cable_pulled(p):  # right after the settings were erased
            real(p)
            if p[0] == 0xF1 and p[8:12] == (0x1F000).to_bytes(4, "little"):
                self.fake.replies.clear()
                self.here = False
                self.fake.write = mock.Mock(side_effect=DeviceError("gone"))
        self.fake.write = cable_pulled
        a.save()
        self.box.showerror.assert_called_once()
        a.destroy()
        self.fake.write, self.here = real, True
        self.fake.boot()  # plugged back in: the keyboard gives itself factory settings
        self.app = a = gui.App(lambda: Keyboard(self.fake), lambda: self.here and self.fake.present())
        self.assertIn("cut short", a.message.cget("text"))
        a.save(); self.wait()
        self.assertEqual(self.in_use()[:2], (True, 6))
        self.assertEqual((self.macros_on_keyboard(), a.message.cget("text")), (macros_before, ""))

    def test_automatic_backups_can_be_loaded(self):
        self.store([1])
        self.replug()
        a = self.change(); self.wait()
        old_style = Path(self.dir.name) / "before-save-1.bin"
        old_style.write_bytes(BLOCK)
        for f in (next(gui.BACKUPS.glob("before-save-*")), old_style):
            with mock.patch.object(gui, "filedialog") as fd:
                fd.askopenfilename.return_value = str(f)
                a._import()
            self.assertEqual(bytes(a.edit), BLOCK, f)
            self.assertEqual(macros.describe(a.macro_edit[1][0]), "A B C")

    def test_save_writes_macros_too_and_undo_reverts_them(self):
        a = self.app
        a.go("Macros"); a._set_macro(macros.text_to_steps("one"))
        self.assertEqual(a.save_btn["state"], "normal")
        a.undo()
        self.assertEqual((a.macro_edit, a.save_btn["state"]), (a.macro_stored, "disabled"))
        a._set_macro(macros.text_to_steps("two")); a.save()
        self.assertEqual(self.macros_on_keyboard()[0], "T W O")
        self.assertFalse(a.pending)  # no restart for macros alone

    def test_swap_does_not_undo_settings_waiting_for_a_replug(self):
        self.fake.watchdog = False
        self.change()  # saved, but the keyboard still runs the old settings
        self.app.destroy()
        self.app = a = gui.App(lambda: Keyboard(self.fake), lambda: self.here and self.fake.present())
        self.fake.watchdog = True
        a.view.select([BY_NAME["Q"], BY_NAME["Z"]]); a._add_swap(); a.save(); self.wait()
        self.assertEqual(self.in_use(), (True, 8, MODE_WAVE, 4))
        self.assertEqual(len(a.stored.swaps), 1)

    def test_fn_shortcut_during_the_restart_is_noticed(self):
        a = self.change()
        self.fake.flash[0x1F200 + 0xD2] = 4
        self.wait()
        self.assertIn("Fn shortcut", a.message.cget("text"))
        self.assertEqual((a.stored.brightness, a.edit.brightness, a.save_btn["state"]), (1, 8, "normal"))
        a.save(); self.wait()
        self.assertEqual((self.in_use()[1], a.message.cget("text")), (8, ""))

    def test_errors_never_stop_the_connection_checks(self):
        a = self.app
        a.connected = False
        with mock.patch.object(gui.App, "_load", side_effect=RuntimeError("boom")), self.assertRaises(RuntimeError):
            a._poll()
        self.assertTrue(a._timer)
        with mock.patch.object(gui.App, "_restore_macros", side_effect=PermissionError("locked")):
            a._poll()
        a._poll()
        self.assertTrue(a.connected)

    def test_window_opens_whatever_the_keyboard_holds(self):
        raw = bytearray(BLOCK)
        for i in (0x0A, 0x0B, 0x26, 0xD2, 0xD3, 0x112, 0x113):
            raw[i] = 0xFE
        raw[0x0A] = 1
        self.fake.flash[0x1F200:0x1F318] = raw
        self.replug()
        a = self.app
        for page in a.PAGES:
            a.go(page); a._tick()
        a.v_bright.set(4); a._changed(); a.save(); self.wait()
        self.assertEqual(a.stored, a.stored.cleaned())

    def test_only_fn_is_not_a_key_mask(self):
        a = self.app
        a.view.select([BY_NAME["W"]]); a._set_mask(); a.v_mode.set(5); a._changed()
        a.view.select([BY_NAME["Fn"]]); a._set_mask()
        self.assertEqual((a.edit.mode, a.edit.mask), (MODE_CUSTOM, []))

    def test_too_long_macro_is_refused_when_made(self):
        a = self.app
        a._set_macro([(1, [BY_NAME["A"]])] * (macros.MAX_STEPS + 1))
        self.box.showinfo.assert_called_once()
        self.assertEqual(a.macro_edit, a.macro_stored)

    def test_profile_names(self):
        a = self.app
        with mock.patch.object(gui, "simpledialog") as ask:
            for name in ("x" * 39 + " y", "NUL", "a.b."):
                ask.askstring.return_value = name
                a.save_profile()
                self.assertIsNotNone(a.preview, name)
                a.delete_profile()
                self.assertFalse(list(gui.PROFILES.iterdir()), name)

    def test_failing_to_store_macros_stops_the_restart(self):
        self.store(range(5))
        before = self.macros_on_keyboard()
        with mock.patch.object(gui, "write_safely", side_effect=OSError("disk full")):
            a = self.change()
        self.box.showerror.assert_called_once()
        self.assertEqual(self.macros_on_keyboard(), before)
        self.assertEqual(bytes(self.fake.flash[0x1F200:0x1F318]), BLOCK)  # nothing at all was changed
        self.assertTrue(a._dirty() and a.connected and not a.pending)

    def test_hostile_backup_files(self):
        a, f = self.app, Path(self.dir.name) / "x.json"
        good = {"settings": bytes(a.edit).hex(), "macros": [""] * 5}
        swaps = a.edit.copy()
        swaps.raw[0xD3], swaps.raw[0xD4:0xDC] = 2, bytes([1, 3, 1, 4] * 2)
        with mock.patch.object(gui, "filedialog") as fd:
            fd.askopenfilename.return_value = str(f)
            for bad in ([], 5, {}, {**good, "macros": 7}, {**good, "macros": [1] * 5}, {**good, "macros": ["zz"] * 5},
                        {**good, "settings": "00"}, {**good, "settings": bytes(swaps).hex()}):
                f.write_text(json.dumps(bad))
                self.box.showerror.reset_mock()
                a._import()
                self.box.showerror.assert_called_once()
            self.assertFalse(a._dirty())
            f.write_text(json.dumps({**good, "macros": [(b"MACRO\xff\xff\x00" + b"\x01" + b"\xff" * 20).hex()] * 5}))
            a._import()
            a.go("Macros"); a._play_macro(); a._tick(); a._save_macro()

    def test_unexpected_errors_are_shown_once_and_logged(self):
        with mock.patch.object(gui, "ROOT", Path(self.dir.name)), mock.patch.object(gui.sys, "stderr", None):
            for _ in range(3):
                try:
                    raise RuntimeError("boom")
                except RuntimeError as e:
                    self.app.report_callback_exception(type(e), e, None)
        self.box.showerror.assert_called_once()
        self.assertIn("boom", (Path(self.dir.name) / "error.log").read_text())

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
