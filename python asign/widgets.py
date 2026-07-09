"""
widgets.py
----------
Reusable UI widgets shared across tabs:

  * ImageCarousel   - a slideshow of facility photo-cards with prev/next
                       arrows, dot indicators, auto-play, and pause-on-hover.
  * attach_row_hover - gives a ttk.Treeview a live highlight on the row under
                       the mouse cursor, without disturbing its other tags.
  * confirm          - a small wrapper around messagebox.askyesno so every
                       call site reads the same way.
"""

import tkinter as tk
from tkinter import ttk, messagebox, font as tkfont
from PIL import Image, ImageTk

import theme


def confirm(title, message, danger=False):
    """Uniform yes/no confirmation prompt used before every state-changing action."""
    icon = "warning" if danger else "question"
    return messagebox.askyesno(title, message, icon=icon)


# ==========================================================================
# Rounded, hover-aware button (ttk buttons can't do real rounded corners)
# ==========================================================================
def _rounded_points(x1, y1, x2, y2, r):
    r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


_BUTTON_PALETTES = {
    "primary": (theme.PRIMARY, theme.PRIMARY_HOVER, theme.PRIMARY_PRESSED, "white"),
    "success": (theme.SUCCESS, theme.SUCCESS_HOVER, "#0f6e3f", "white"),
    "danger": (theme.DANGER, theme.DANGER_HOVER, "#932b25", "white"),
    "neutral": (theme.NEUTRAL, theme.NEUTRAL_HOVER, "#cfd4e2", theme.TEXT),
    "ghost": (theme.SURFACE, theme.NEUTRAL, theme.NEUTRAL_HOVER, theme.PRIMARY),
}


class RoundedButton(tk.Canvas):
    """A pill-shaped button drawn on a Canvas, with real hover/press colour states."""

    def __init__(self, parent, text, command=None, style="primary",
                 container_bg=None, radius=16, padx=20, pady=10,
                 font=None, width=None, circle=False):
        self.bg_color, self.hover_color, self.press_color, self.fg_color = \
            _BUTTON_PALETTES.get(style, _BUTTON_PALETTES["primary"])
        self.command = command
        self.text = text
        self.radius = radius
        self._font = font or tkfont.Font(family=theme.FONT_FAMILY, size=10, weight="bold")
        container_bg = container_bg or theme.BG

        text_w = self._font.measure(text)
        text_h = self._font.metrics("linespace")
        w = width or (text_w + padx * 2)
        h = text_h + pady * 2
        if circle:
            w = h = max(w, h)
            self.radius = w / 2

        super().__init__(parent, width=w, height=h, highlightthickness=0,
                          bg=container_bg, bd=0, cursor="hand2")
        self._w, self._h = w, h
        self._draw(self.bg_color)

        self.bind("<Enter>", lambda e: self._draw(self.hover_color))
        self.bind("<Leave>", lambda e: self._draw(self.bg_color))
        self.bind("<ButtonPress-1>", lambda e: self._draw(self.press_color))
        self.bind("<ButtonRelease-1>", self._on_release)

    def _draw(self, color):
        self.delete("all")
        pts = _rounded_points(1, 1, self._w - 1, self._h - 1, self.radius)
        self.create_polygon(pts, smooth=True, fill=color, outline=color)
        self.create_text(self._w / 2, self._h / 2, text=self.text,
                          fill=self.fg_color, font=self._font)

    def _on_release(self, event):
        self._draw(self.hover_color)
        inside = 0 <= event.x <= self._w and 0 <= event.y <= self._h
        if inside and self.command:
            self.command()

    def set_text(self, text):
        self.text = text
        self._draw(self.bg_color)


# ==========================================================================
# Image carousel / slider
# ==========================================================================
class ImageCarousel(ttk.Frame):
    def __init__(self, master, width=620, height=320, autoplay_ms=4500, on_select=None):
        super().__init__(master, style="Surface.TFrame")
        self.disp_w = width
        self.disp_h = height
        self.autoplay_ms = autoplay_ms
        self.on_select = on_select

        self._paths = []
        self._captions = []
        self._index = 0
        self._photo = None
        self._after_id = None
        self._paused = False

        outer = ttk.Frame(self, style="Surface.TFrame")
        outer.pack(fill="both", expand=True, padx=2, pady=2)

        row = ttk.Frame(outer, style="Surface.TFrame")
        row.pack(fill="both", expand=True)

        self.prev_btn = ttk.Button(row, text="\u2039", width=3, style="Nav.TButton",
                                    command=self.show_prev)
        self.prev_btn.pack(side="left", fill="y")

        self.canvas = tk.Canvas(row, width=self.disp_w, height=self.disp_h,
                                 highlightthickness=0, bg=theme.SURFACE, cursor="hand2")
        self.canvas.pack(side="left", padx=6, pady=6)
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Enter>", lambda e: self._set_paused(True))
        self.canvas.bind("<Leave>", lambda e: self._set_paused(False))

        self.next_btn = ttk.Button(row, text="\u203a", width=3, style="Nav.TButton",
                                    command=self.show_next)
        self.next_btn.pack(side="left", fill="y")

        self.dots_frame = ttk.Frame(outer, style="Surface.TFrame")
        self.dots_frame.pack(pady=(0, 8))

        self._placeholder_text_id = None

    # ---- public API ----------------------------------------------------
    def set_slides(self, paths, captions=None):
        """Replace the slide list. `paths` is a list of image file paths."""
        keep_index = self._index if paths and len(paths) == len(self._paths) else 0
        self._paths = list(paths)
        self._captions = list(captions) if captions else [""] * len(self._paths)
        self._index = min(keep_index, max(len(self._paths) - 1, 0))
        self._rebuild_dots()
        self._render()
        self._restart_autoplay()

    def show_prev(self):
        if not self._paths:
            return
        self._index = (self._index - 1) % len(self._paths)
        self._render()
        self._restart_autoplay()

    def show_next(self):
        if not self._paths:
            return
        self._index = (self._index + 1) % len(self._paths)
        self._render()
        self._restart_autoplay()

    def go_to(self, index):
        if not self._paths:
            return
        self._index = index % len(self._paths)
        self._render()
        self._restart_autoplay()

    def destroy(self):
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
        super().destroy()

    # ---- internals -------------------------------------------------------
    def _set_paused(self, paused):
        self._paused = paused

    def _on_click(self, _event):
        if self.on_select and self._paths:
            self.on_select(self._index)

    def _rebuild_dots(self):
        for w in self.dots_frame.winfo_children():
            w.destroy()
        self._dot_labels = []
        for i in range(len(self._paths)):
            dot = tk.Label(self.dots_frame, text="\u25CF", font=("Segoe UI", 9),
                            bg=theme.SURFACE, fg=theme.BORDER, cursor="hand2")
            dot.pack(side="left", padx=3)
            dot.bind("<Button-1>", lambda e, idx=i: self.go_to(idx))
            self._dot_labels.append(dot)

    def _update_dots(self):
        for i, dot in enumerate(getattr(self, "_dot_labels", [])):
            dot.configure(fg=theme.PRIMARY if i == self._index else theme.BORDER)

    def _render(self):
        self.canvas.delete("all")
        if not self._paths:
            self.canvas.create_rectangle(0, 0, self.disp_w, self.disp_h,
                                          fill=theme.NEUTRAL, outline="")
            self.canvas.create_text(self.disp_w / 2, self.disp_h / 2,
                                     text="No facilities to display",
                                     fill=theme.MUTED_TEXT, font=("Segoe UI", 12, "bold"))
            return
        path = self._paths[self._index]
        try:
            img = Image.open(path)
            img = img.resize((self.disp_w, self.disp_h), Image.LANCZOS)
            self._photo = ImageTk.PhotoImage(img)
            self.canvas.create_image(0, 0, anchor="nw", image=self._photo)
        except Exception:
            self.canvas.create_rectangle(0, 0, self.disp_w, self.disp_h,
                                          fill=theme.NEUTRAL, outline="")
            self.canvas.create_text(self.disp_w / 2, self.disp_h / 2,
                                     text="Image unavailable", fill=theme.MUTED_TEXT)
        caption = self._captions[self._index] if self._index < len(self._captions) else ""
        if caption:
            self.canvas.create_text(10, self.disp_h - 12, anchor="w", text=caption,
                                     fill="white", font=("Segoe UI", 8))
        self._update_dots()

    def _restart_autoplay(self):
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
        if self.autoplay_ms and len(self._paths) > 1:
            self._after_id = self.after(self.autoplay_ms, self._auto_advance)

    def _auto_advance(self):
        if not self._paused and self._paths:
            self._index = (self._index + 1) % len(self._paths)
            self._render()
        self._after_id = self.after(self.autoplay_ms, self._auto_advance)


# ==========================================================================
# Treeview row hover highlight
# ==========================================================================
def attach_row_hover(tree, hover_tag="hoverrow"):
    """
    Adds a live highlight to the row under the mouse. Keeps whatever other
    tags a row already has (status colours, alternating stripes) and only
    swaps in the hover background while the cursor is over that row.
    """
    state = {"current": None, "backup": None}

    def on_motion(event):
        row = tree.identify_row(event.y)
        if row == state["current"]:
            return
        _restore(tree, state)
        if row:
            state["current"] = row
            state["backup"] = tree.item(row, "tags")
            new_tags = tuple(t for t in state["backup"] if t != hover_tag) + (hover_tag,)
            tree.item(row, tags=new_tags)

    def on_leave(_event):
        _restore(tree, state)

    tree.bind("<Motion>", on_motion, add="+")
    tree.bind("<Leave>", on_leave, add="+")


def _restore(tree, state):
    if state["current"] is not None:
        try:
            if tree.exists(state["current"]):
                tree.item(state["current"], tags=state["backup"])
        except Exception:
            pass
        state["current"] = None
        state["backup"] = None


def restripe(tree, iids=None):
    """Re-applies alternating oddrow/evenrow tags (call after any refresh)."""
    children = iids if iids is not None else tree.get_children()
    for i, iid in enumerate(children):
        existing = [t for t in tree.item(iid, "tags") if t not in ("oddrow", "evenrow")]
        stripe = "oddrow" if i % 2 else "evenrow"
        tree.item(iid, tags=tuple(existing) + (stripe,))


def page_header(parent, title, subtitle=None):
    """Consistent page title + optional subtitle + thin accent divider."""
    wrap = tk.Frame(parent, bg=theme.BG)
    wrap.pack(fill="x", pady=(0, 14))
    tk.Label(wrap, text=title, bg=theme.BG, fg=theme.TEXT,
              font=(theme.FONT_FAMILY, 19, "bold")).pack(anchor="w")
    if subtitle:
        tk.Label(wrap, text=subtitle, bg=theme.BG, fg=theme.MUTED_TEXT,
                  font=(theme.FONT_FAMILY, 10)).pack(anchor="w", pady=(2, 8))
    else:
        tk.Frame(wrap, height=8, bg=theme.BG).pack()
    tk.Frame(wrap, bg=theme.PRIMARY, height=3).pack(fill="x", pady=(2, 0))
    return wrap


# ==========================================================================
# Soft "elevated card" illusion using plain nested frames (no canvas maths,
# so it can't misrender regardless of platform/theme quirks).
# ==========================================================================
def shadow_wrap(parent, bg_behind=None):
    """
    Returns (outer, card) where `outer` is a thin frame coloured like a soft
    shadow and `card` is the actual white surface sitting on top of it,
    offset by a couple of pixels so a sliver of shadow shows on the
    bottom-right edge. Pack/grid `outer`, then put content inside `card`.
    """
    bg_behind = bg_behind or theme.BG
    outer = tk.Frame(parent, bg=theme.SHADOW)
    card = tk.Frame(outer, bg=theme.SURFACE, highlightthickness=1,
                     highlightbackground=theme.BORDER, highlightcolor=theme.BORDER)
    card.pack(fill="both", expand=True, padx=(0, 3), pady=(0, 3))
    return outer, card


# ==========================================================================
# Stat card (dashboard tiles): icon chip + big value + caption, on a soft card
# ==========================================================================
class StatCard(tk.Frame):
    """
    A dashboard stat tile. Construct it, then place it on screen via its
    `.outer` attribute (the shadowed wrapper), e.g. `card.outer.grid(...)`.
    """
    def __init__(self, master, icon, value, label, accent=theme.PRIMARY):
        self.outer = tk.Frame(master, bg=theme.SHADOW)
        super().__init__(self.outer, bg=theme.SURFACE, highlightthickness=1,
                          highlightbackground=theme.BORDER, highlightcolor=theme.BORDER)
        tk.Frame.pack(self, fill="both", expand=True, padx=(0, 3), pady=(0, 3))

        pad = tk.Frame(self, bg=theme.SURFACE)
        pad.pack(fill="both", expand=True, padx=16, pady=14)

        chip = tk.Canvas(pad, width=42, height=42, highlightthickness=0, bg=theme.SURFACE)
        chip.pack(anchor="w")
        chip.create_oval(1, 1, 41, 41, fill=accent, outline="")
        chip.create_text(21, 21, text=icon, font=("Segoe UI Emoji", 16), fill="white")

        self.value_label = tk.Label(pad, text=str(value), bg=theme.SURFACE, fg=theme.TEXT,
                                     font=(theme.FONT_FAMILY, 22, "bold"))
        self.value_label.pack(anchor="w", pady=(10, 0))
        tk.Label(pad, text=label, bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                  font=(theme.FONT_FAMILY, 9)).pack(anchor="w")


# ==========================================================================
# Sidebar navigation item (plain tk widgets => reliable hover without ttk
# style-map edge cases inside a custom-coloured sidebar)
# ==========================================================================
class NavItem(tk.Frame):
    def __init__(self, master, icon, text, command):
        super().__init__(master, bg=theme.SIDEBAR_BG, cursor="hand2")
        self.command = command
        self._active = False

        self.accent = tk.Frame(self, bg=theme.SIDEBAR_BG, width=4)
        self.accent.pack(side="left", fill="y")

        inner = tk.Frame(self, bg=theme.SIDEBAR_BG)
        inner.pack(side="left", fill="both", expand=True, padx=(10, 4), pady=9)

        self.icon_label = tk.Label(inner, text=icon, bg=theme.SIDEBAR_BG,
                                    font=("Segoe UI Emoji", 12), fg=theme.SIDEBAR_TEXT)
        self.icon_label.pack(side="left")
        self.text_label = tk.Label(inner, text=text, bg=theme.SIDEBAR_BG, fg=theme.SIDEBAR_TEXT,
                                    font=(theme.FONT_FAMILY, 10, "bold"), anchor="w")
        self.text_label.pack(side="left", padx=(10, 0), fill="x", expand=True)

        self._widgets = [self, inner, self.icon_label, self.text_label]
        for w in self._widgets:
            w.bind("<Button-1>", lambda e: self.command())
            w.bind("<Enter>", lambda e: self._on_enter())
            w.bind("<Leave>", lambda e: self._on_leave())

    def _on_enter(self):
        if not self._active:
            self._paint(theme.SIDEBAR_BG_HOVER)

    def _on_leave(self):
        if not self._active:
            self._paint(theme.SIDEBAR_BG)

    def _paint(self, bg):
        for w in (self, self.icon_label, self.text_label):
            w.configure(bg=bg)
        for child in self.winfo_children():
            if isinstance(child, tk.Frame) and child is not self.accent:
                child.configure(bg=bg)

    def set_active(self, active):
        self._active = active
        if active:
            self._paint(theme.SIDEBAR_BG_ACTIVE)
            self.accent.configure(bg=theme.SIDEBAR_ACCENT)
            self.text_label.configure(fg="white")
        else:
            self._paint(theme.SIDEBAR_BG)
            self.accent.configure(bg=theme.SIDEBAR_BG)
            self.text_label.configure(fg=theme.SIDEBAR_TEXT)
