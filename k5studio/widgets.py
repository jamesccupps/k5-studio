"""Dark-theme building blocks on plain Tkinter."""
import ctypes
import tkinter as tk

BG, PANEL, RAISED, LINE = "#14151a", "#1c1e25", "#282b35", "#353945"
TEXT, DIM, ACCENT, ACCENT_HI = "#eceef2", "#9aa1af", "#e5354b", "#f2495e"
GOOD, WARN = "#4cc38a", "#f0b429"
_scale = 1.0


def setup(root):
    """Call once, right after creating the window."""
    global _scale
    dpi = root.winfo_fpixels("1i") / 96
    # The window is about 790 x 1140 at 100%: shrink it on a small screen rather than lose the Save button.
    _scale = max(.6, min(dpi, (root.winfo_screenheight() - 80 * dpi) / 800, root.winfo_screenwidth() / 1150))
    root.tk.call("tk", "scaling", _scale * 96 / 72)
    root.configure(bg=BG)
    root.bind("<Map>", lambda e: e.widget is root and _dark_title(root), add="+")


def _dark_title(root):
    def bgr(c):
        return int(c[5:7] + c[3:5] + c[1:3], 16)
    try:  # 20: dark mode (Windows 10); 35, 36: caption and text colour (Windows 11). Older ones ignore them.
        for attribute, value in ((20, 1), (35, bgr(BG)), (36, bgr(TEXT))):
            v = ctypes.c_uint(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(root.wm_frame(), 16)), attribute,
                                                       ctypes.byref(v), 4)
    except (OSError, ValueError):
        pass


def px(n):
    return round(n * _scale)


def font(size=10, bold=False):
    return ("Segoe UI", size, "bold" if bold else "normal")


def frame(parent, bg=PANEL, **kw):
    return tk.Frame(parent, bg=bg, **kw)


def label(parent, text="", size=10, bold=False, color=TEXT, **kw):
    kw.setdefault("bg", parent["bg"])
    return tk.Label(parent, text=text, font=font(size, bold), fg=color, justify="left", anchor="w", **kw)


class Button(tk.Button):
    KINDS = {"normal": (RAISED, LINE, TEXT), "accent": (ACCENT, ACCENT_HI, "#ffffff"), "nav": (BG, PANEL, DIM)}

    def __init__(self, parent, text, command, kind="normal", size=10, **kw):
        self.base, self.hover, fg = self.KINDS[kind]
        kw = {"padx": px(12), "pady": px(6), **kw}
        super().__init__(parent, text=text, command=command, font=font(size, kind == "accent"), fg=fg, bg=self.base,
                         activebackground=self.hover, activeforeground="#ffffff", disabledforeground="#5b606d",
                         relief="flat", bd=0, cursor="hand2",
                         highlightthickness=1, highlightbackground=self.base, highlightcolor=TEXT, **kw)
        self.bind("<Enter>", lambda e: self["state"] == "normal" and self.config(bg=self.hover))
        self.bind("<Leave>", lambda e: self["state"] == "normal" and self.config(bg=self.base))

    def enable(self, on):
        self.config(state="normal" if on else "disabled", bg=self.base if on else RAISED,
                    cursor="hand2" if on else "arrow")


class Toggle(tk.Frame):
    """On/off switch with a caption."""

    def __init__(self, parent, text, variable, command):
        super().__init__(parent, bg=parent["bg"], cursor="hand2")
        self.var, self.command = variable, command
        self.art = tk.Canvas(self, width=px(38), height=px(22), bg=self["bg"], takefocus=1,
                             highlightthickness=1, highlightbackground=self["bg"], highlightcolor=TEXT)
        self.art.pack(side="left")
        text = label(self, text)
        text.pack(side="left", padx=(px(8), 0))
        for w in (self, self.art, text):
            w.bind("<Button-1>", self._flip)
        self.art.bind("<space>", self._flip)
        variable.trace_add("write", lambda *_: self._paint())
        self._paint()

    def _flip(self, _=None):
        self.var.set(not self.var.get())
        self.command()

    def _paint(self):
        on, c, r = self.var.get(), self.art, px(9)
        c.delete("all")
        y, x0, x1 = px(12), px(11), px(28)
        c.create_line(x0, y, x1, y, width=r * 2, capstyle="round", fill=ACCENT if on else LINE)
        x, k = (x1 if on else x0), px(6)
        c.create_oval(x - k, y - k, x + k, y + k, fill="#ffffff", outline="")


class Segmented(tk.Frame):
    """A row of choices: options is [(caption, value)]."""

    def __init__(self, parent, options, variable, command):
        super().__init__(parent, bg=RAISED)
        self.var, self.buttons = variable, []
        for text, value in options:
            b = tk.Button(self, text=text, font=font(10), relief="flat", bd=0, padx=px(11), pady=px(4), cursor="hand2",
                          activebackground=LINE, activeforeground=TEXT,
                          command=lambda v=value: (variable.set(v), command()))
            b.pack(side="left", padx=1, pady=1)
            self.buttons.append((b, value))
        variable.trace_add("write", lambda *_: self._paint())
        self._paint()

    def _paint(self):
        for b, value in self.buttons:
            on = value == self.var.get()
            b.config(bg=ACCENT if on else RAISED, fg="#ffffff" if on else DIM)


class Slider(tk.Canvas):
    def __init__(self, parent, variable, top, command, width=250):
        super().__init__(parent, width=px(width + 34), height=px(26), bg=parent["bg"], cursor="hand2", takefocus=1,
                         highlightthickness=1, highlightbackground=parent["bg"], highlightcolor=TEXT)
        self.var, self.top, self.command, self.len = variable, top, command, px(width - 20)
        self.bind("<Button-1>", self._drag)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<Left>", lambda e: self._set(variable.get() - 1))
        self.bind("<Right>", lambda e: self._set(variable.get() + 1))
        variable.trace_add("write", lambda *_: self._paint())
        self._paint()

    def _drag(self, e):
        self._set(round((e.x - px(10)) / self.len * self.top))

    def _set(self, v):
        v = min(self.top, max(0, v))
        if v != self.var.get():
            self.var.set(v)
            self.command()

    def _paint(self):
        self.delete("all")
        x0, y, k = px(10), px(14), px(7)
        x = x0 + self.len * self.var.get() / self.top
        self.create_line(x0, y, x0 + self.len, y, width=px(5), capstyle="round", fill=LINE)
        self.create_line(x0, y, x, y, width=px(5), capstyle="round", fill=ACCENT)
        self.create_oval(x - k, y - k, x + k, y + k, fill="#ffffff", outline="")
        self.create_text(x0 + self.len + px(24), y, text=self.var.get(), fill=TEXT, font=font(10, True))


class Tile(tk.Frame):
    """A choice shown as a tiny keyboard. show() draws a {key: rgb} frame on it."""
    COLS, ROWS = 32, 5

    def __init__(self, parent, text, value, variable, command, keys, zoom=3):
        super().__init__(parent, bg=RAISED, cursor="hand2", highlightthickness=2, highlightbackground=RAISED)
        self.var, self.value = variable, value
        zoom = max(2, round(zoom * _scale))
        self.small = tk.PhotoImage(master=self, width=self.COLS, height=self.ROWS)
        self.big = tk.PhotoImage(master=self, width=self.COLS * zoom, height=self.ROWS * zoom * 2)
        self.zoom = zoom
        self.cells = [[next((k for k in keys if k.y == y and k.x <= (x + .5) / 2 < k.x + k.w), None)
                       for x in range(self.COLS)] for y in range(self.ROWS)]
        art = tk.Label(self, image=self.big, bg="#000000", bd=0)
        art.pack(padx=px(3), pady=(px(3), 0))
        self.caption = tk.Label(self, text=text, bg=RAISED, fg=DIM, font=font(9))
        self.caption.pack()
        for w in (self, art, self.caption):
            w.bind("<Button-1>", lambda e: (variable.set(value), command()))
        variable.trace_add("write", lambda *_: self._paint())
        self._paint()

    def _paint(self):
        on = self.var.get() == self.value
        self.config(highlightbackground=ACCENT if on else RAISED)
        self.caption.config(fg=TEXT if on else DIM)

    def show(self, colours):
        self.small.put(" ".join("{" + " ".join("#%02x%02x%02x" % colours[k] if k else "#000000" for k in row) + "}"
                                for row in self.cells))
        self.tk.call(self.big, "copy", self.small, "-zoom", self.zoom, self.zoom * 2)


def strip(root, stops_rgb, width, height):
    """A small gradient picture."""
    img = tk.PhotoImage(master=root, width=width, height=height)
    row = []
    for x in range(width):
        t = x / (width - 1) * (len(stops_rgb) - 1)
        i = min(int(t), len(stops_rgb) - 2)
        row.append("#%02x%02x%02x" % tuple(round(a + (b - a) * (t - i))
                                           for a, b in zip(stops_rgb[i], stops_rgb[i + 1])))
    img.put(" ".join(["{" + " ".join(row) + "}"] * height))
    return img


def listbox(parent, **kw):
    return tk.Listbox(parent, bg=RAISED, fg=TEXT, selectbackground=ACCENT, selectforeground="#ffffff", relief="flat",
                      bd=0, highlightthickness=0, activestyle="none", exportselection=False, font=font(10), **kw)


def entry(parent, variable, width):
    return tk.Entry(parent, textvariable=variable, width=width, bg=RAISED, fg=TEXT, insertbackground=TEXT,
                    relief="flat", font=font(11), highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT)


def app_icon(root, size=64):
    """A red keycap, drawn rather than shipped as a file."""
    img, r = tk.PhotoImage(master=root, width=size, height=size), size // 5

    def inside(x, y, m, r):
        lo, hi = m + r, size - 1 - m - r
        dx, dy = max(lo - x, 0, x - hi), max(lo - y, 0, y - hi)
        return m <= x < size - m and m <= y < size - m and dx * dx + dy * dy <= r * r
    for y in range(size):
        for x in range(size):
            if inside(x, y, size // 5, r // 2):
                img.put(ACCENT, (x, y))
            elif inside(x, y, 2, r):
                img.put("#7d1626", (x, y))
    return img
