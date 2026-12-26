"""K5 Studio window."""
import ctypes
import json
import re
import sys
import time
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog

from . import __version__, effects, hidio, looks, macros
from .hidio import DeviceError
from .layout import BY_NAME, FN, KEYS, WIDTH
from .paths import data_dir, write_safely
from .protocol import Keyboard
from .settings import MODE_CUSTOM, MODE_MASK, MODE_WAVE, BlankSettings, Settings
from .widgets import (BG, DIM, GOOD, LINE, PANEL, TEXT, WARN, Button, Segmented, Slider, Tile, Toggle, app_icon,
                      entry, font, frame, label, listbox, px, setup, strip)

ROOT = data_dir()
PREFS, BACKUPS, PROFILES = ROOT / "k5studio.json", ROOT / "backups", ROOT / "profiles"
STASH = BACKUPS / "save-in-progress.json"  # what a save under way must end with: settings, cleared macros
KEEP_BACKUPS = 30
FRAME = 50  # ms between animation frames
SWATCHES = ["#ff0000", "#ff6000", "#ffc000", "#80ff00", "#00ff00", "#00ffa0",
            "#00ffff", "#0080ff", "#0000ff", "#8000ff", "#ff00ff", "#ffffff", "#000000"]
GROUPS = {"light": ("Lighting", (150, 90, 20)), "macro": ("Macros", (110, 70, 160)), "mouse": ("Mouse", (30, 110, 120)),
          "media": ("Sound and media", (45, 110, 60)), "keys": ("Keys", (62, 72, 96)), "danger": ("Careful", (165, 40, 40))}
PLAIN = (46, 49, 60)
MACRO_KEYS = "NM,./"
_VK = {0x1B: "Esc", 0x08: "Backspace", 0x2E: "Del", 0x09: "Tab", 0x14: "Caps", 0x0D: "Enter", 0x20: "Space",
       0x21: "PgUp", 0x22: "PgDn", 0x25: "Left", 0x26: "Up", 0x27: "Right", 0x28: "Down", 0x5B: "LWin",
       0xBD: "-", 0xBB: "=", 0xDB: "[", 0xDD: "]", 0xDC: "\\", 0xBA: ";", 0xDE: "'", 0xBC: ",", 0xBE: ".", 0xBF: "/"}
_SYM = {"Shift_L": "LShift", "Shift_R": "RShift", "Control_L": "LCtrl", "Control_R": "RCtrl",
        "Alt_L": "LAlt", "Alt_R": "AltGr"}


def key_from_event(e):
    name = _SYM.get(e.keysym) or _VK.get(e.keycode)
    if not name and (0x30 <= e.keycode <= 0x39 or 0x41 <= e.keycode <= 0x5A):
        name = chr(e.keycode)
    return BY_NAME.get(name)


RESTARTING = "Saved. The keyboard is restarting (about 2 seconds)…"
REPLUG = "Saved, but the keyboard didn't restart. Unplug it and plug it back in to use the new settings."


class KeyboardView(tk.Canvas):
    """Drawing of the K5. Pages decide the colours and what clicking does."""

    def __init__(self, parent):
        self.U, self.PAD = px(56), px(14)
        super().__init__(parent, width=round(WIDTH * self.U) + self.PAD * 2, height=5 * self.U + self.PAD * 2,
                         bg=BG, highlightthickness=0)
        self.selected, self.on_change, self.selectable = set(), lambda: None, True
        self.on_click = None  # called with the key instead of selecting it
        self._adding, self._items, self._colours, self._drawn = True, {}, {}, {}
        self.on_hit = lambda k: None  # any click on a key, for effect previews
        w, h = round(WIDTH * self.U) + self.PAD * 2, 5 * self.U + self.PAD * 2
        self._round(px(1), px(1), w - px(1), h - px(1), px(14), fill="#0c0d10", outline=LINE)
        g = px(2)
        for k in KEYS:
            x, y = self.PAD + k.x * self.U, self.PAD + k.y * self.U
            r = self._round(x + g, y + g, x + k.w * self.U - g, y + self.U - g, px(7), width=2)
            mid = x + k.w * self.U / 2
            t = self.create_text(mid, y + self.U * .31, text=k.name, font=font(10, True))
            f = self.create_text(mid, y + self.U * .7, text=FN.get(k.name, ("",))[0], font=("Segoe UI", -px(10)),
                                 width=k.w * self.U - px(8), justify="center")
            self._items[k] = r, t, f
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.paint({})

    def _round(self, x0, y0, x1, y1, r, **kw):
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
               x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
        return self.create_polygon([p for i in range(0, len(pts), 2) for p in pts[i:i + 2]], smooth=True, **kw)

    def key_at(self, e):
        x, y = (e.x - self.PAD) / self.U, (e.y - self.PAD) / self.U
        return next((k for k in KEYS if k.x <= x < k.x + k.w and k.y <= y < k.y + 1), None)

    def _press(self, e):
        k = self.key_at(e)
        if k:
            self.on_hit(k)
        if k and self.on_click:
            self.on_click(k)
        elif k and self.selectable:
            self._adding = k not in self.selected
            self._set(k)

    def _drag(self, e):
        k = self.key_at(e)
        if k and self.selectable and not self.on_click:
            self._set(k)

    def _set(self, k):
        if (k in self.selected) != self._adding:
            (self.selected.add if self._adding else self.selected.discard)(k)
            self.paint(self._colours)
            self.on_change()

    def select(self, keys):
        self.selected = set(keys)
        self.paint(self._colours)
        self.on_change()

    def paint(self, colours):
        self._colours = colours
        for k, (r, *texts) in self._items.items():
            rgb, picked = tuple(colours.get(k, PLAIN)), k in self.selected
            bright = rgb[0] * .3 + rgb[1] * .59 + rgb[2] * .11 > 120
            old = self._drawn.get(k, (None, None, None))
            self._drawn[k] = rgb, picked, bright
            # Only touch what changed: this runs for every key on every animation frame.
            if rgb != old[0]:
                self.itemconfig(r, fill="#%02x%02x%02x" % rgb)
            if picked != old[1]:
                self.itemconfig(r, outline="#ffffff" if picked else "#30333d")
            if bright != old[2]:
                for t in texts:
                    self.itemconfig(t, fill="#101114" if bright else TEXT)


class Recorder(tk.Toplevel):
    def __init__(self, parent, done):
        super().__init__(parent)
        self.title("Record a macro")
        self.resizable(False, False)
        self.transient(parent)
        self.done, self.steps, self.held, self.last = done, [], [], None
        self._released = {}
        self.configure(bg=PANEL)
        label(self, padx=px(16), pady=px(16), wraplength=px(400),
              text="Type your macro now, then click Finish. Timing is recorded too. "
                   "Shortcuts such as Win or Alt+Tab still act on Windows while recording.").pack()
        self.text = label(self, "Waiting…", 11, padx=px(16), wraplength=px(400))
        self.text.pack(fill="x")
        bar = frame(self, padx=px(16), pady=px(16))
        bar.pack(fill="x")
        Button(bar, "Finish", self._finish, "accent", takefocus=False).pack(side="right")
        Button(bar, "Cancel", self.destroy, takefocus=False).pack(side="right", padx=px(8))
        self.bind("<KeyPress>", self._down)
        self.bind("<KeyRelease>", self._up)
        self.grab_set()
        self.focus_force()

    def _add(self):
        now = time.monotonic()
        delay = 20 if self.last is None else max(1, round((now - self.last) * 1000))
        self.last = now
        self.steps.append((delay, list(self.held)))
        self.text.config(text=macros.describe(self.steps)[-300:])

    def _down(self, e):
        k = key_from_event(e)
        if k in self._released:  # auto-repeat arrives as release + press: ignore both
            self.after_cancel(self._released.pop(k))
        elif k and k not in self.held:
            self.held.append(k)
            self._add()
        return "break"

    def _up(self, e):
        k = key_from_event(e)
        if k in self.held and k not in self._released:
            self._released[k] = self.after(1, self._release, k)
        return "break"

    def _release(self, k):
        self._released.pop(k, None)
        if k in self.held:
            self.held.remove(k)
            self._add()

    def _finish(self):
        for k in list(self.held):
            self._release(k)
        self.destroy()
        if self.steps:
            self.done(self.steps)


class App(tk.Tk):
    PAGES = ("Lighting", "Keys", "Macros", "Fn shortcuts", "Profiles")

    def __init__(self, open_keyboard=Keyboard, is_connected=lambda: hidio.find() is not None):
        super().__init__()
        self.title("K5 Studio")
        setup(self)
        self.icon = app_icon(self)
        self.iconphoto(True, self.icon)
        self.resizable(False, False)
        self._open, self._is_connected = open_keyboard, is_connected
        self.stored = self.edit = None      # what the keyboard holds / what the window shows
        self._timer = None
        self._restart_by = 0                # give up waiting for a restart after this time
        self.pending = self._gone = self._loading = self.connected = False
        self.saved = None                   # what a save under way should leave on the keyboard
        self.notice = ""                    # something the user should know, shown until the next save
        self._cleared = False               # a restart has cleared macros that aren't back yet
        self._closing = 0                   # close as soon as the macros are back, or at this time
        self.blocked = None                 # why this keyboard can't be saved to, if it can't
        self.firmware, self.page, self.preview = (0, 0, 0), None, None
        self._hits, self._hit_id, self._play = [], 0, None  # typing-effect and macro previews under way
        self._start, self._animation, self._ticks = time.monotonic(), None, 0
        self.macro_edit, self.macro_stored = [([], 10)] * 5, [([], 10)] * 5
        try:
            self.prefs = json.loads(PREFS.read_text())
        except (OSError, ValueError):
            self.prefs = {}
        self._build()
        self.go("Lighting")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._poll()
        self._animate()

    # layout
    def _build(self):
        side = frame(self, BG, padx=px(10), pady=px(14))
        side.pack(side="left", fill="y")
        label(side, "K5 Studio", 15, True).pack(anchor="w", padx=px(8), pady=(0, px(14)))
        self.nav = {}
        for name in self.PAGES:
            b = self.nav[name] = Button(side, name, lambda n=name: self.go(n), "nav", 11, anchor="w", width=13)
            b.pack(fill="x", pady=px(1))
        self.status = label(side, "", 9, color=DIM, wraplength=px(135))
        label(side, f"K5 Studio {__version__}", 8, color=DIM).pack(side="bottom", anchor="w", padx=px(8))
        self.status.pack(side="bottom", anchor="w", padx=px(8))

        main = frame(self, BG, padx=px(6), pady=px(14))
        main.pack(side="left", fill="both", expand=True, padx=(0, px(12)))
        self.view = KeyboardView(main)
        self.view.pack()
        self.view.on_change = self._selection_changed
        self.view.on_hit = self._hit
        self.bind("<KeyPress>", self._typed)
        self.hint = label(main, "", 10, color=DIM)
        self.hint.pack(fill="x", pady=(px(8), px(8)))
        holder = frame(main)
        holder.pack(fill="both", expand=True)
        holder.grid_rowconfigure(0, weight=1)
        holder.grid_columnconfigure(0, weight=1)
        self.pages = {}
        for name, build in zip(self.PAGES, (self._lighting, self._keys, self._macros, self._guide, self._profiles)):
            f = self.pages[name] = frame(holder, padx=px(18), pady=px(14))
            f.grid(row=0, column=0, sticky="nsew")
            build(f)
        foot = frame(main, BG)
        foot.pack(fill="x", pady=(px(12), 0))
        self.save_btn = Button(foot, "Save to keyboard", self.save, "accent", 11)
        self.save_btn.pack(side="right")
        self.undo_btn = Button(foot, "Undo changes", self.undo)
        self.undo_btn.pack(side="right", padx=px(8))
        self.message = label(foot, "", 10, True)
        self.message.pack(side="left")
        self.bind("<Control-s>", lambda e: self.save_btn["state"] == "normal" and self.save())

    @staticmethod
    def _row(f, text):
        row = frame(f)
        row.pack(fill="x", pady=px(4))
        label(row, text, color=DIM, width=13).pack(side="left")
        return row

    def _lighting(self, f):
        self.v_on, self.v_usb3 = tk.BooleanVar(), tk.BooleanVar()
        self.v_mode, self.v_bright, self.v_speed = tk.IntVar(), tk.IntVar(), tk.IntVar()
        self.v_wave, self.v_typing = tk.IntVar(), tk.IntVar()
        go = self._changed
        bottom = frame(f)
        bottom.pack(side="bottom", fill="x")
        label(bottom, "Typing effect:  click a key above, or just type, to try it", bold=True).pack(anchor="w")
        row = frame(bottom)
        row.pack(anchor="w", pady=(px(5), 0))
        self.typing_tiles = [Tile(row, name, i, self.v_typing, go, KEYS) for i, name in enumerate(effects.TYPING)]
        left, right = frame(f), frame(f)
        left.pack(side="left", anchor="n", padx=(0, px(28)), pady=(0, px(14)))
        right.pack(side="left", anchor="n")
        row = self._row(left, "Lights")
        Toggle(row, "On", self.v_on, go).pack(side="left")
        Toggle(row, "USB 3 port (brighter)", self.v_usb3, go).pack(side="left", padx=px(20))
        Segmented(self._row(left, "Show"), [("My colors", MODE_CUSTOM), ("Wave effect", MODE_WAVE),
                                            ("Key mask", MODE_MASK)], self.v_mode, go).pack(side="left")
        Slider(self._row(left, "Brightness"), self.v_bright, 8, go).pack(side="left")
        Slider(self._row(left, "Wave speed"), self.v_speed, 7, go).pack(side="left")

        right.grid_rowconfigure(0, minsize=px(200))
        self.colour_panel, self.wave_panel = frame(right), frame(right)
        for p in (self.colour_panel, self.wave_panel):
            p.grid(row=0, column=0, sticky="nsew")
        label(self.wave_panel, "Wave effect", bold=True).grid(row=0, column=0, columnspan=4, sticky="w")
        self.wave_tiles = [Tile(self.wave_panel, name, i, self.v_wave, go, KEYS) for i, name in enumerate(effects.WAVES)]
        for i, t in enumerate(self.wave_tiles):
            t.grid(row=1 + i // 4, column=i % 4, padx=(0, px(8)), pady=(px(6), 0))
        for t in self.typing_tiles:
            t.pack(side="left", padx=(0, px(8)))

        c = self.colour_panel
        label(c, "1.  Choose keys (click or drag on the picture)", bold=True).pack(anchor="w")
        row = frame(c)
        row.pack(anchor="w", pady=(px(5), px(10)))
        for name, keys in [("All", KEYS), ("None", [])] + [(g, looks.group(g)) for g in looks.GROUPS]:
            Button(row, name, lambda k=keys: self.view.select(k), size=9, padx=px(8), pady=px(3)).pack(
                side="left", padx=(0, px(5)))
        label(c, "2.  Click a color", bold=True).pack(anchor="w")
        row = frame(c)
        row.pack(anchor="w", pady=(px(5), px(10)))
        for colour in SWATCHES:
            s = tk.Canvas(row, width=px(26), height=px(26), bg=colour, cursor="hand2", highlightthickness=1,
                          highlightbackground=LINE)
            s.pack(side="left", padx=(0, px(4)))
            s.bind("<Button-1>", lambda e, v=colour: self._paint(tuple(bytes.fromhex(v[1:]))))
        Button(row, "More…", self._pick, size=9, padx=px(8), pady=px(3)).pack(side="left", padx=px(4))
        label(c, "Or use a theme (all keys, or just the ones you chose)", bold=True).pack(anchor="w")
        row = frame(c)
        row.pack(anchor="w", pady=(px(5), 0))
        self.strips = {}
        for name, stops in looks.THEMES.items():
            img = self.strips[name] = strip(self, [tuple(bytes.fromhex(x)) for x in stops], px(54), px(10))
            Button(row, name, lambda n=name: self._theme(n), size=9, padx=px(5), pady=px(4), image=img,
                   compound="top").pack(side="left", padx=(0, px(5)))

    def _keys(self, f):
        left, right = frame(f), frame(f)
        left.pack(side="left", anchor="n", padx=(0, px(32)))
        right.pack(side="left", anchor="n")
        label(left, "Swapped keys", 11, True).pack(anchor="w")
        self.swap_list = listbox(left, height=5, width=26)
        self.swap_list.pack(anchor="w", pady=px(6))
        row = frame(left)
        row.pack(anchor="w")
        self.swap_btn = Button(row, "Swap the 2 chosen keys", self._add_swap)
        self.swap_btn.pack(side="left")
        Button(row, "Remove", self._remove_swap).pack(side="left", padx=px(6))
        self.v_flags = {}
        for name, text in (("six_key", "6-key rollover (for BIOS and older systems)"),
                           ("fast_release", "Fast key release (turn off if keys double-type)"),
                           ("fn_on_left_alt", "Left Alt works as Fn, and Fn as Alt"),
                           ("esc_is_tilde", "Esc key types ~")):
            v = self.v_flags[name] = tk.BooleanVar()
            Toggle(right, text, v, self._changed).pack(anchor="w", pady=px(4))
        label(right, "Key mask", 11, True).pack(anchor="w", pady=(px(12), 0))
        self.mask_label = label(right, color=DIM, wraplength=px(480))
        self.mask_label.pack(anchor="w", pady=px(4))
        Button(right, "Use the chosen keys as the key mask", self._set_mask).pack(anchor="w")

    SPEEDS = (("4x faster", 3), ("2x faster", 5), ("Normal", 10), ("2x slower", 20), ("4x slower", 40))

    def _macros(self, f):
        left, right = frame(f), frame(f)
        left.pack(side="left", anchor="n", padx=(0, px(28)))
        right.pack(side="left", anchor="n", fill="both", expand=True)
        self.macro_list = listbox(left, height=5, width=26)
        self.macro_list.pack()
        self.macro_list.bind("<<ListboxSelect>>", lambda e: self._refresh())
        self.macro_text = label(right, "", 11, wraplength=px(560))
        self.macro_text.pack(anchor="w", pady=(0, px(10)))
        row = frame(right)
        row.pack(anchor="w")
        self.v_text = tk.StringVar()
        entry(row, self.v_text, 40).pack(side="left", ipady=px(4))
        Button(row, "Make it type this", self._macro_text).pack(side="left", padx=px(8))
        Button(row, "Record keys…",
               lambda: self._slot() is not None and Recorder(self, self._set_macro)).pack(side="left")
        row = frame(right)
        row.pack(anchor="w", pady=px(10))
        label(row, "Speed", color=DIM).pack(side="left", padx=(0, px(10)))
        self.v_mspeed = tk.IntVar(value=10)
        Segmented(row, self.SPEEDS, self.v_mspeed, self._macro_speed).pack(side="left")
        row = frame(right)
        row.pack(anchor="w")
        self.macro_save = Button(row, "Save this macro", self._save_macro, "accent")
        self.macro_save.pack(side="left")
        self.play_btn = Button(row, "Play preview", self._play_macro)
        self.play_btn.pack(side="left", padx=px(8))
        Button(row, "Clear", lambda: self._set_macro([])).pack(side="left")
        label(right, "Macros work as soon as they're saved. Don't store passwords: anyone using the keyboard "
              "can play them.", 9, color=DIM, wraplength=px(560)).pack(anchor="w", pady=(px(12), 0))

    def _guide(self, f):
        self.guide_text = label(f, "", 15, True, wraplength=px(860))
        self.guide_text.pack(anchor="w", pady=(px(4), px(16)))
        row = frame(f)
        row.pack(anchor="w")
        for name, rgb in GROUPS.values():
            tk.Frame(row, bg="#%02x%02x%02x" % rgb, width=px(16), height=px(16)).pack(side="left")
            label(row, name, color=DIM).pack(side="left", padx=(px(6), px(18)))

    def _profiles(self, f):
        left, right = frame(f), frame(f)
        left.pack(side="left", anchor="n", padx=(0, px(28)))
        right.pack(side="left", anchor="n")
        self.profile_list = listbox(left, height=7, width=28)
        self.profile_list.pack()
        self.profile_list.bind("<<ListboxSelect>>", lambda e: self._preview_profile())
        self.profile_list.bind("<Double-Button-1>", lambda e: self.use_profile())
        label(right, "A profile keeps your lighting, colors and key settings. Macros stay as they are.",
              color=DIM, wraplength=px(520)).pack(anchor="w")
        row = frame(right)
        row.pack(anchor="w", pady=px(10))
        self.use_btn = Button(row, "Use this profile", self.use_profile, "accent")
        self.use_btn.pack(side="left")
        Button(row, "Save current as…", self.save_profile).pack(side="left", padx=px(8))
        self.delete_btn = Button(row, "Delete", self.delete_profile)
        self.delete_btn.pack(side="left")
        label(right, "Full backup", 11, True).pack(anchor="w", pady=(px(16), 0))
        label(right, "One file with everything, macros included. Loading one only fills in the window: nothing changes "
              "on the keyboard until you save.", color=DIM, wraplength=px(520)).pack(anchor="w", pady=px(4))
        row = frame(right)
        row.pack(anchor="w", pady=px(4))
        Button(row, "Save a backup file…", self._export).pack(side="left")
        Button(row, "Load a backup file…", self._import).pack(side="left", padx=px(8))

    def go(self, page):
        self.page, self.preview, self._play = page, None, None
        self._hits.clear()
        for name, b in self.nav.items():
            on = name == page
            b.base = PANEL if on else BG
            b.config(bg=b.base, fg=TEXT if on else DIM)
        self.pages[page].tkraise()
        v = self.view
        v.selected = set()
        v.selectable = page in ("Lighting", "Keys")
        v.on_click = self._click_macro_key if page == "Macros" else None
        v.unbind("<Motion>")
        v.unbind("<Leave>")
        if page == "Fn shortcuts":
            v.bind("<Motion>", lambda e: self._explain(v.key_at(e)))
            v.bind("<Leave>", lambda e: self._explain(None))
            self._explain(None)
        if page == "Profiles":
            self._list_profiles()
        self._refresh()

    def _explain(self, k):
        self.guide_text.config(
            text="Point at a key to see what it does with Fn." if k is None else
            f"Fn + {k.name}:  {FN[k.name][1]}" if k.name in FN else f"{k.name} does nothing extra with Fn.")

    def report_callback_exception(self, kind, error, tb):
        """An unexpected error: say so and keep a record, where Tk would only print to a console nobody sees."""
        text = "".join(traceback.format_exception(kind, error, tb))
        if sys.stderr:
            sys.stderr.write(text)
        try:
            write_safely(ROOT / "error.log", f"K5 Studio {__version__}, {time.strftime('%Y-%m-%d %H:%M:%S')}\n{text}")
            where = f"\n\nDetails are in {ROOT / 'error.log'}"
        except OSError:
            where = ""
        if text != self._last_error:  # not once per animation frame
            self._last_error = text
            messagebox.showerror("K5 Studio", f"Something went wrong: {error}{where}", parent=self)

    _last_error = None

    # connection
    def _poll(self):
        if self._timer:
            self.after_cancel(self._timer)
        try:
            self._check_connection()
        finally:  # whatever went wrong, keep looking
            self._timer = self.after(200 if self.pending or self._closing else 1000, self._poll)

    def _check_connection(self):
        try:
            here = self._is_connected()
        except OSError:
            here = False
        if not here:
            if self.connected or self.stored is None:
                self.connected, self._gone = False, True
                self._refresh()
        elif not self.connected:
            self.connected = True
            restarted = self._gone
            self._load()  # first: it puts macros back, which needs to know a restart was pending
            if self.connected and restarted and self.pending:
                self.pending = False
                self._refresh()
        elif self.pending and time.monotonic() > self._restart_by:
            self._refresh()
        if self._closing and (not self._cleared or time.monotonic() > self._closing):
            self._closing = 0
            self.after_idle(self._finish_closing)

    def destroy(self):
        for timer in (self._timer, self._animation):
            if timer:
                self.after_cancel(timer)
        super().destroy()

    def close(self):
        if self._closing:
            return
        if (self._dirty() or self.macro_edit != self.macro_stored) and not messagebox.askokcancel(
                "Unsaved changes", "You have changes that aren't saved to the keyboard. Close anyway?", parent=self):
            return
        if self._cleared:  # the keyboard is restarting and its macros exist only on this PC
            self._closing = time.monotonic() + 12
            self.message.config(text="Putting your macros back, then closing…", fg=GOOD)
        else:
            self.destroy()

    def _finish_closing(self):
        if self._cleared:
            messagebox.showwarning("Macros", "The keyboard didn't come back in time. Open K5 Studio with it plugged in to "
                                   "put its macros back.", parent=self)
        self.destroy()

    def _load(self):
        keep = self.edit if self._dirty() else None
        try:
            with self._open() as k:
                self.firmware, self.blocked = k.version(), k.why_unsupported()
                unfinished = None if self.blocked else self._restore_macros(k)
                self.stored = k.read_settings()
                fresh = [k.read_macro(i) for i in range(5)]
        except BlankSettings:
            return self._offer_repair()
        except (DeviceError, ValueError, OSError) as e:
            self.connected = False  # still starting up: the next poll tries again
            self.status.config(text=str(e), fg=WARN)
            return
        self.macro_edit = [new if old == was else old
                           for new, old, was in zip(fresh, self.macro_edit, self.macro_stored)]
        self.macro_stored = fresh
        self.edit = keep or self.stored.copy()
        if self.pending and self.saved is not None and self.stored != self.saved:
            self.edit = keep or self.saved.copy()
            self.notice = "An Fn shortcut changed the settings during the save. Save again to use yours."
        elif unfinished and not self.pending and not keep:
            self.edit = self.stored.with_choices_of(unfinished)
            if self._dirty():
                self.notice = "The last save was cut short. Click Save to put your settings back, or Undo to leave them."
        self._show()

    def _offer_repair(self):
        """The keyboard's settings are blank: a save was cut short. Offer the newest backup of them."""
        backup = None
        for f in sorted(BACKUPS.glob("before-save-*"), reverse=True):
            try:
                backup = self._read_backup(f)[0]
                break
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                pass
        self.stored = Settings.example()
        self.stored.brightness = 0  # differs from what's offered, so Save is on
        self.edit = self.edit or backup or Settings.example()
        self.notice = "A save was cut short. Click Save to put your settings back."
        self._show()

    # window <-> settings
    def _can_save(self):
        return self.connected and not self.blocked

    def _dirty(self):
        return self.edit is not None and self.edit != self.stored


    def _show(self):
        s = self.edit
        self._loading = True
        self.v_on.set(s.lights_on)
        self.v_mode.set(s.mode)
        self.v_wave.set(s.wave_effect)
        self.v_typing.set(min(s.typing_effect, 6))
        self.v_speed.set(s.effect_speed)
        self.v_bright.set(s.brightness)
        self.v_usb3.set(s.usb3_brightness)
        for name, v in self.v_flags.items():
            v.set(getattr(s, name))
        self._loading = False
        self._refresh()

    def _changed(self):
        if self._loading or self.edit is None:
            return
        s = self.edit
        s.lights_on, s.brightness, s.effect_speed = self.v_on.get(), self.v_bright.get(), self.v_speed.get()
        s.wave_effect, s.typing_effect = self.v_wave.get(), self.v_typing.get()
        s.usb3_brightness = self.v_usb3.get()
        for name, v in self.v_flags.items():
            if getattr(s, name) != v.get():
                setattr(s, name, v.get())
        if self.v_mode.get() != s.mode:
            try:
                s.mode = self.v_mode.get()
            except ValueError:
                messagebox.showinfo("Key mask", "First choose which keys should work: on the Keys page, click them and "
                                                "then “Use the chosen keys as the key mask”.", parent=self)
                self.v_mode.set(s.mode)
        self._refresh()

    def _refresh(self):
        s, dirty = self.edit, self._dirty() or self.macro_edit != self.macro_stored
        self.save_btn.enable(dirty and self._can_save())
        self.undo_btn.enable(dirty)
        if self.connected:
            a, b, c = self.firmware
            self.status.config(text=f"●  Connected\nCherry Xtrfy K5V2\nFirmware {a}.{b}{c}", fg=GOOD)
        elif self.pending:
            self.status.config(text="●  Restarting…", fg=WARN)
        else:
            self.status.config(text="●  Not connected\nPlug in your K5.", fg=WARN)
        if self.pending:
            waiting = time.monotonic() < self._restart_by
            self.message.config(text=RESTARTING if waiting else REPLUG, fg=GOOD if waiting else WARN)
        else:
            self.message.config(text=self.blocked or self.notice or ("Unsaved changes" if dirty else ""), fg=WARN)
        if s is None:
            return
        self.swap_list.delete(0, "end")
        for a, b in s.swaps:
            self.swap_list.insert("end", f"  {a.name}  ↔  {b.name}")
        self.mask_label.config(text=f"{', '.join(k.name for k in s.mask) or 'No keys chosen'}.  When the mask is on "
                                    "(Lighting, Show), only these keys work. Fn + K turns it off.")
        self._list_macros()
        self._paint_view()
        self._selection_changed()

    def _paint_view(self):
        """Colour the picture for the current page and say what it shows."""
        s, v = self.edit, self.view
        if self.page == "Keys":
            moved = {k for p in s.swaps for k in p}
            v.paint({k: (110, 86, 190) if k in moved else (36, 130, 92) for k in KEYS if k in moved or k in s.mask})
            hint = "Click or drag to choose keys. Purple keys are swapped, green keys are in the key mask."
        elif self.page == "Macros":
            now = self._slot()
            v.paint({BY_NAME[c]: (229, 53, 75) if i == now else GROUPS["macro"][1] for i, c in enumerate(MACRO_KEYS)})
            hint = "Hold Fn and press one of these keys to play its macro. Click one to edit it."
        elif self.page == "Fn shortcuts":
            v.paint({k: GROUPS[FN[k.name][2]][1] for k in KEYS if k.name in FN})
            hint = "These work on the keyboard itself, with or without this app."
        else:
            s = self.preview or s
            v.paint(self._light(s))
            if self.page == "Lighting":
                (self.wave_panel if s.mode == MODE_WAVE else self.colour_panel).tkraise()
            showing = ("The lights are off. Your colors are shown faintly." if not s.lights_on else
                       f"Live preview: {effects.WAVES[s.wave_effect]}." if s.mode == MODE_WAVE else
                       "This is how your keyboard will look.")
            if s.lights_on and s.brightness < 3:
                showing += f"  It's dim because brightness is {s.brightness} of 8."
            hint = f"Profile preview.  {showing}" if self.preview else showing
        self.hint.config(text=hint)

    # previews
    def _light(self, s):
        """{key: rgb} the keyboard would be showing right now with settings s."""
        now = time.monotonic()
        if not s.lights_on:
            return {k: tuple(round(c * .25) for c in s.key_colour(k)) for k in KEYS}
        if s.mode == MODE_WAVE:
            out = effects.dim(effects.wave(s.wave_effect, (now - self._start) * 1000, s.effect_speed),
                              max(1, s.brightness))
        else:
            out = effects.dim({k: s.key_colour(k) for k in KEYS}, s.brightness)
        for key, at in list(self._hits):
            extra = effects.typing(s.typing_effect, key, (now - at) * 1000) if s.typing_effect != effects.OFF else None
            if extra is None:
                self._hits.remove((key, at))
            else:
                out = effects.add(out, extra)
        return out

    def _hit(self, key):
        if self.page in ("Lighting", "Profiles"):
            self._hits = (self._hits + [(key, time.monotonic())])[-6:]

    def _typed(self, e):
        if isinstance(e.widget, tk.Widget) and e.widget.winfo_toplevel() is self and (k := key_from_event(e)):
            self._hit(k)

    def _animate(self):
        self._animation = self.after(FRAME, self._animate)
        self._tick()

    def _tick(self):
        self._ticks += 1
        if self.edit is None or self.state() != "normal":
            return
        if self.page == "Macros" and self._play:
            self._step_macro()
        if self.page not in ("Lighting", "Profiles") or (self.focus_displayof() is None and self._ticks % 5):
            return  # in the background, 4 frames a second is plenty
        s = self.preview if self.page == "Profiles" and self.preview else self.edit
        if s.lights_on and (s.mode == MODE_WAVE or self._hits or self._was_hit):
            self.view.paint(self._light(s))
        self._was_hit = bool(self._hits)
        if self.page == "Lighting" and self._ticks % 2 == 0:
            self._draw_tiles(s)

    _was_hit = False

    def _draw_tiles(self, s):
        ms = (time.monotonic() - self._start) * 1000
        if s.mode == MODE_WAVE:
            for t in self.wave_tiles:
                t.show(effects.wave(t.value, ms, s.effect_speed))
        turn, at = divmod(ms, 1100)
        key = BY_NAME["GKSOC"[int(turn) % 5]]
        for t in self.typing_tiles:
            extra = effects.typing(t.value, key, at) if t.value != effects.OFF else None
            t.show(extra or dict.fromkeys(KEYS, (0, 0, 0)))

    def _play_macro(self):
        steps, speed = self.macro_edit[self._slot() or 0]
        at, plan = 0, []
        for delay, keys in steps:
            at += delay * speed / 10
            plan.append((at / 1000, keys))
        self._play = (time.monotonic() + .2, plan) if plan else None

    def _step_macro(self):
        began, plan = self._play
        at = time.monotonic() - began
        held = next((keys for t, keys in reversed(plan) if t <= at), [])
        self.view.paint({k: (76, 195, 138) for k in held})
        if at > plan[-1][0] + .3:
            self._play = None
            self._paint_view()

    def _selection_changed(self):
        self.swap_btn.enable(len(self.view.selected) == 2)

    # colours
    def _colour(self, colours):
        self.edit.set_colours(colours)
        self.edit.mode, self.edit.lights_on = MODE_CUSTOM, True
        if self.edit.brightness == 0:
            self.edit.brightness = 4
        self._show()

    def _paint(self, rgb):
        if self.edit is None:
            return
        if not self.view.selected:
            messagebox.showinfo("Colors", "Choose some keys first: click them on the picture, or use All.", parent=self)
            return
        self._colour({k: rgb for k in self.view.selected})

    def _theme(self, name):
        if self.edit is not None:
            self._colour(looks.gradient(looks.THEMES[name], self.view.selected or KEYS))

    def _pick(self):
        rgb, _ = colorchooser.askcolor(parent=self)
        if rgb:
            self._paint(tuple(int(v) for v in rgb))

    # keys
    def _add_swap(self):
        if self.edit is None:
            return
        pair = tuple(sorted(self.view.selected, key=KEYS.index))
        try:
            self.edit.swaps = self.edit.swaps + [pair]
        except ValueError as e:
            messagebox.showinfo("Key swap", f"Can't add that swap: {e}.", parent=self)
            return
        self.view.select([])
        self._refresh()

    def _remove_swap(self):
        if self.edit is not None and (sel := self.swap_list.curselection()):
            swaps = self.edit.swaps
            del swaps[sel[0]]
            self.edit.swaps = swaps
            self._refresh()

    def _set_mask(self):
        if self.edit is None:
            return
        keys = [k for k in KEYS if k in self.view.selected and k.name != "Fn"]  # Fn always works
        if not keys and self.edit.mode == MODE_MASK:
            self.edit.mode = MODE_CUSTOM
        self.edit.mask = keys
        self.view.select([])
        self._show()

    # macros
    def _slot(self):
        sel = self.macro_list.curselection()
        return sel[0] if sel else None

    def _click_macro_key(self, k):
        if k.name in MACRO_KEYS:
            self.macro_list.selection_clear(0, "end")
            self.macro_list.selection_set(MACRO_KEYS.index(k.name))
            self._refresh()

    def _list_macros(self):
        slot = self._slot() or 0
        self.macro_list.delete(0, "end")
        for i, (steps, _) in enumerate(self.macro_edit):
            star = "  (not saved)" if self.macro_edit[i] != self.macro_stored[i] else ""
            self.macro_list.insert("end", f"  M{i + 1}   Fn + {MACRO_KEYS[i]}   {'set' if steps else 'empty'}{star}")
        self.macro_list.selection_set(slot)
        steps, speed = self.macro_edit[slot]
        text = macros.describe(steps)
        self.macro_text.config(text=f"M{slot + 1} presses:  {text[:240]}{'…' if len(text) > 240 else ''}" if steps
                               else f"M{slot + 1} is empty. Type some text below, or record keys.")
        self.v_mspeed.set(speed)
        self.play_btn.enable(bool(steps))
        self.macro_save.enable(self._can_save() and self.macro_edit[slot] != self.macro_stored[slot])

    def _set_macro(self, steps, speed=None):
        i = self._slot()
        if i is None:
            return
        if len(steps) > macros.MAX_STEPS:
            messagebox.showinfo("Macro", "That's too long for the keyboard, so nothing was changed. The most is about "
                                f"{macros.MAX_STEPS // 2} key presses.", parent=self)
            return
        self.macro_edit[i] = (steps, speed or (self.macro_edit[i][1] if steps else 10))
        self._refresh()

    def _macro_text(self):
        try:
            steps = macros.text_to_steps(self.v_text.get())
            macros.encode(steps)
        except ValueError as e:
            messagebox.showinfo("Macro", f"{str(e)[0].upper()}{str(e)[1:]}.", parent=self)
            return
        self._set_macro(steps)

    def _macro_speed(self):
        i = self._slot()
        if i is not None and self.macro_edit[i][0]:
            self._set_macro(self.macro_edit[i][0], self.v_mspeed.get())

    def _save_macro(self):
        i = self._slot()
        if i is None or not self._agree():
            return
        try:
            with self._open() as k:
                self._restore_macros(k)
                k.save_macro(i, *self.macro_edit[i])
                self.macro_edit[i] = self.macro_stored[i] = k.read_macro(i)
        except (DeviceError, ValueError, OSError) as e:
            messagebox.showerror("Macro", str(e), parent=self)
        self._refresh()

    # saving
    def _agree(self):
        if self.prefs.get("agreed"):
            return True
        if not messagebox.askokcancel(
                "Before the first save",
                "K5 Studio is unofficial. It saves to the same memory the keyboard's own Fn shortcuts use, and it "
                "can't write to the keyboard's firmware. After saving, the keyboard restarts and stops typing for about 2 "
                "seconds.\n\nDon't unplug the keyboard while saving. If a save is cut "
                "short, the keyboard should start with its factory settings.\n\nSave now?", parent=self):
            return False
        self.prefs["agreed"] = True
        try:
            write_safely(PREFS, json.dumps(self.prefs))
        except OSError:
            pass  # it only asks again next time
        return True

    def save(self):
        """Write everything that changed: macros and swaps apply at once, the rest after a restart."""
        if self.edit is None or not self._agree():
            return
        try:
            with self._open() as k:
                self._save_to(k)
        except (DeviceError, ValueError, OSError) as e:
            messagebox.showerror("Save", f"{str(e)[:1].upper()}{str(e)[1:]}", parent=self)
        self._show()
        self._poll()

    def _save_to(self, k):
        self._restore_macros(k)  # a restart that went wrong may have left some waiting
        try:
            now = k.read_settings()
        except BlankSettings:
            now = self.stored
        if now != self.stored:
            self.stored = now
            if not messagebox.askokcancel("Settings changed", "The keyboard's settings changed since they were loaded, "
                                          "probably from an Fn shortcut. Save yours over them?", parent=self):
                return
        self._back_up()
        for i in range(5):
            if self.macro_edit[i] != self.macro_stored[i]:
                k.save_macro(i, *self.macro_edit[i])
                self.macro_edit[i] = self.macro_stored[i] = k.read_macro(i)
        self.edit = self.edit.cleaned()
        if not self._dirty():
            return
        only_swaps = self.stored.copy()
        only_swaps.swaps = self.edit.swaps
        if only_swaps == self.edit and not self.pending and not self.notice:
            k.set_swaps_live(self.edit.swaps)
            self.stored = k.read_settings()
            if self.stored == self.edit:
                return
            # The keyboard was still running older settings and saved those too: do it the full way.
        plan = k.restart_plan()
        macros_now = k.read_macros_twice(plan[2])
        # On disk before anything on the keyboard changes, for when power or the cable goes halfway.
        write_safely(STASH, json.dumps({"settings": bytes(self.edit).hex(),
                                        "macros": {str(i): raw.hex() for i, raw in macros_now.items()}}))
        k.save_settings(self.edit)
        self.stored, self.saved, self.notice = self.edit.copy(), self.edit.copy(), ""
        self.pending, self._gone, self._restart_by = True, False, time.monotonic() + 8
        try:
            self._cleared = bool(plan[2])
            restarted = k.restart(plan, self.edit)
        except DeviceError:
            self._restart_by = 0
            raise
        if restarted:
            self.connected, self._gone = False, True  # the poll picks it up when it's back
        else:
            self._restart_by = 0
            self._restore_macros(k)

    def _back_up(self):
        BACKUPS.mkdir(parents=True, exist_ok=True)
        write_safely(BACKUPS / f"before-save-{time.strftime('%Y%m%d-%H%M%S')}.json",
                     self._as_backup(self.stored, self.macro_stored))
        for old in sorted(BACKUPS.glob("before-save-*"))[:-KEEP_BACKUPS]:
            old.unlink()

    def _restore_macros(self, k):
        """Finish a save that restarted the keyboard: put back the macros that cleared, even if the app was
        closed in between. Returns the settings it should have left if the keyboard has others."""
        try:
            data = json.loads(STASH.read_text())
            settings = Settings(bytes.fromhex(data["settings"]))
            wanted = {int(slot): bytes.fromhex(raw) for slot, raw in data["macros"].items()}
            if not all(0 <= i < 5 and raw[:5] == macros.MAGIC for i, raw in wanted.items()):
                raise ValueError("not macros")
        except FileNotFoundError:
            return
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            return self._set_aside(STASH)  # unreadable: keep the file, but don't let it block connecting
        # With identical serial numbers, the settings just saved are what tells one K5 from another.
        try:
            same = k.read_settings() == settings
        except BlankSettings:
            same = False
        if wanted and not same and not messagebox.askyesno(
                "Macros waiting", "Some macros weren't put back after an earlier save. Put them on the keyboard that's "
                "plugged in now?\n\nChoose No if this is a different keyboard, or if you no longer want them.", parent=self):
            self._cleared = False
            return self._set_aside(STASH)
        for slot, raw in wanted.items():
            now = k.read_macro_raw(slot)
            # Just after our own restart the slot must end up exactly as it was. Otherwise only fill an
            # empty one: a macro may have been recorded on the keyboard since.
            if now != raw and (self.pending or not now):
                k.write_macro_raw(slot, raw)
        if any(k.read_macro_raw(i) != raw for i, raw in wanted.items()):
            self._set_aside(STASH)
        else:
            STASH.unlink()
        self._cleared = False
        return None if same else settings

    @staticmethod
    def _set_aside(path):
        try:
            path.replace(path.with_name(f"unfinished-save-{time.strftime('%Y%m%d-%H%M%S')}.json"))
        except OSError:
            pass

    def undo(self):
        self.notice = ""
        self.macro_edit = list(self.macro_stored)
        if self.stored is not None:
            self.edit = self.stored.copy()
            self._show()

    # profiles
    def _profile_path(self):
        sel = self.profile_list.curselection()
        return PROFILES / f"{self.profile_list.get(sel[0]).strip()}.json" if sel else None

    def _list_profiles(self, choose=None):
        self.profile_list.delete(0, "end")
        for i, p in enumerate(sorted(PROFILES.glob("*.json"), key=lambda p: p.stem.lower())):
            self.profile_list.insert("end", f"  {p.stem}")
            if p.stem == choose:
                self.profile_list.selection_set(i)
        self._preview_profile()

    def _read_profile(self, path):
        try:
            return self.stored.with_choices_of(self._read_backup(path)[0])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):  # the last: no keyboard yet
            return None

    def _preview_profile(self):
        path = self._profile_path()
        self.preview = self._read_profile(path) if path else None
        self.use_btn.enable(self.preview is not None and self._can_save())
        self.delete_btn.enable(path is not None)
        if self.edit is not None:
            self._paint_view()

    def save_profile(self):
        if self.edit is None:
            return
        name = simpledialog.askstring("Save profile", "Name for this profile:", parent=self)
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name or "").strip(" .")[:40].strip(" .")
        if not name:
            return
        if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name):
            name += " profile"  # Windows reserves these names
        path = PROFILES / f"{name}.json"
        if path.exists() and not messagebox.askokcancel("Save profile", f"Replace the profile “{name}”?", parent=self):
            return
        try:
            write_safely(path, json.dumps({"k5studio": 1, "settings": bytes(self.edit).hex()}, indent=1))
        except OSError as e:
            messagebox.showerror("Save profile", f"Couldn't save the profile: {e}", parent=self)
        self._list_profiles(name)

    def use_profile(self):
        if self.preview is None or not self._can_save():
            return
        if self._dirty() and not messagebox.askokcancel(
                "Unsaved changes", "Your unsaved changes will be replaced by this profile. Continue?", parent=self):
            return
        self.edit = self.preview.copy()
        self._show()
        if self._dirty():
            self.save()

    def delete_profile(self):
        path = self._profile_path()
        if path and messagebox.askokcancel("Delete profile", f"Delete the profile “{path.stem}”? This can't be undone.",
                                           parent=self):
            try:
                path.unlink(missing_ok=True)
            except OSError as e:
                messagebox.showerror("Delete profile", f"Couldn't delete it: {e}", parent=self)
            self._list_profiles()

    # backup files
    @staticmethod
    def _as_backup(settings, macro_list):
        return json.dumps({"k5studio": 1, "settings": bytes(settings).hex(),
                           "macros": [macros.encode(*m).hex() for m in macro_list]}, indent=1)

    @staticmethod
    def _read_backup(path):
        """(settings, macros or None) from a backup, a profile, or an early version's .bin copy."""
        raw = Path(path).read_bytes()
        if raw[:1] != b"{":
            return Settings(raw), None
        data = json.loads(raw)
        loaded = [macros.decode(bytes.fromhex(m)) for m in data["macros"]] if "macros" in data else None
        if loaded is not None and (len(loaded) != 5 or any(len(s) > macros.MAX_STEPS for s, _ in loaded)):
            raise ValueError("wrong macros")
        return Settings(bytes.fromhex(data["settings"])), loaded

    def _export(self):
        if self.edit is None:
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".json", initialfile="my-k5.json",
                                            filetypes=[("K5 backup", "*.json")])
        if path:
            try:
                write_safely(Path(path), self._as_backup(self.edit, self.macro_edit))
            except (OSError, ValueError) as e:
                messagebox.showerror("Backup", f"Couldn't save the backup: {e}", parent=self)

    def _import(self):
        if self.edit is None:
            return
        path = filedialog.askopenfilename(parent=self, initialdir=str(BACKUPS) if BACKUPS.is_dir() else None,
                                          filetypes=[("K5 backup", "*.json *.bin")])
        if not path:
            return
        try:
            settings, loaded = self._read_backup(path)
            settings = self.stored.with_choices_of(settings)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            messagebox.showerror("Backup", "That file isn't a K5 Studio backup.", parent=self)
            return
        self.edit, self.macro_edit = settings, loaded or self.macro_edit
        self._show()


def self_test(report):
    """Build every page without a keyboard, and check the data folder. For testing the packaged app."""
    lines, code = [f"K5 Studio {__version__}", f"data: {ROOT}", f"python: {sys.version.split()[0]}"], 0
    try:
        def no_keyboard():
            raise DeviceError("self-test")
        app = App(no_keyboard, lambda: False)
        app.stored = Settings.example()
        app.edit = app.stored.copy()
        app._show()
        for page in app.PAGES:
            app.go(page)
            app._tick()
            app.update()
        for n in range(7):
            effects.wave(n, 1000)
        app.destroy()
        existed = ROOT.is_dir()
        write_safely(ROOT / "self-test.tmp-check", "ok")
        (ROOT / "self-test.tmp-check").unlink()
        if not existed:
            ROOT.rmdir()
        lines.append("ok")
    except Exception:
        lines.append(traceback.format_exc())
        code = 1
    Path(report).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return code


def _show_running_copy():
    u = ctypes.windll.user32
    u.FindWindowW.restype = ctypes.c_void_p
    h = u.FindWindowW("TkTopLevel", "K5 Studio")
    if h:
        u.ShowWindow(ctypes.c_void_p(h), 9)
        u.SetForegroundWindow(ctypes.c_void_p(h))
    return bool(h)


def main(args=()):
    if args[:1] == ["--self-test"] and len(args) == 2:
        return self_test(args[1])
    ctypes.windll.kernel32.CreateMutexW(None, False, "JamesCupps.K5Studio")  # Setup looks for it; held until exit
    if _show_running_copy():
        return 0
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("JamesCupps.K5Studio")  # its own taskbar icon
    except (AttributeError, OSError):
        pass
    App().mainloop()
    return 0
