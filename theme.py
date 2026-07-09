"""
theme.py
--------
Central colour palette and ttk style configuration for the app, including
hover/active-state styling for buttons and tabs (ttk widgets automatically
switch to the 'active' style state on mouse-over, so mapping that state is
enough to get real hover feedback without any manual event binding).

Everything lives on the `AppTheme` class now (palette as class attributes,
`apply()` / `style_treeview_tags()` as methods) instead of being spread
across bare module-level names and functions.

For backward compatibility with existing call sites elsewhere in the app
(`theme.BG`, `theme.apply_theme(root)`, `theme.style_treeview_tags(tree)`,
etc.), the module still exposes the same names at the top level - they're
just thin references to `AppTheme` now rather than independent globals.
"""

from tkinter import ttk


class AppTheme:
    """Palette + ttk style configuration for the whole application."""

    # ---- palette --------------------------------------------------------
    BG = "#f4f6fb"
    SURFACE = "#ffffff"
    BORDER = "#e2e6ef"
    TEXT = "#1f2430"
    MUTED_TEXT = "#6b7280"

    PRIMARY = "#4a63e8"
    PRIMARY_HOVER = "#3950c9"
    PRIMARY_PRESSED = "#2e40a3"

    SUCCESS = "#1a9a5c"
    SUCCESS_HOVER = "#158049"

    DANGER = "#d64545"
    DANGER_HOVER = "#b8362f"

    NEUTRAL = "#eef0f6"
    NEUTRAL_HOVER = "#dfe3ee"

    ROW_ALT = "#f7f9fd"
    ROW_HOVER = "#eaf0ff"
    ROW_SELECT = "#dbe4ff"

    # ---- sidebar / topbar (custom navigation shell) ------------------
    SIDEBAR_BG = "#1c2036"
    SIDEBAR_BG_ACTIVE = "#262b4a"
    SIDEBAR_BG_HOVER = "#242844"
    SIDEBAR_TEXT = "#e8eaf5"
    SIDEBAR_TEXT_ACTIVE = "#ffffff"
    SIDEBAR_TEXT_MUTED = "#8b90ab"
    SIDEBAR_ACCENT = "#7b8cff"
    SHADOW = "#c7ccdc"
    TOPBAR_BG = SURFACE

    STATUS_COLORS = {
        "Pending": "#c9820a",
        "Approved": "#1a9a5c",
        "Cancelled": "#c1362e",
        "Completed": "#5b6472",
    }

    CONDITION_COLORS = {
        "Good": "#1a9a5c",
        "Fair": "#c9820a",
        "Under Maintenance": "#c1633a",
        "Out of Service": "#96322f",
    }

    STAT_ACCENTS = ["#4a63e8", "#1a9a5c", "#c9820a", "#3aa0a3", "#c1633a"]

    FONT_FAMILY = "Segoe UI"

    def __init__(self, root=None):
        """Optionally applies the theme immediately if a Tk root is given."""
        self.style = None
        if root is not None:
            self.apply(root)

    # ---- ttk style setup --------------------------------------------------
    @classmethod
    def apply(cls, root):
        """Configures `root` and returns the ttk.Style instance used."""
        root.configure(bg=cls.BG)
        style = ttk.Style(root)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure(".", background=cls.BG, foreground=cls.TEXT, font=(cls.FONT_FAMILY, 10))
        style.configure("TFrame", background=cls.BG)
        style.configure("Surface.TFrame", background=cls.SURFACE)
        style.configure("TLabelframe", background=cls.BG, borderwidth=1, relief="solid",
                         bordercolor=cls.BORDER)
        style.configure("TLabelframe.Label", background=cls.BG, foreground=cls.TEXT,
                         font=(cls.FONT_FAMILY, 10, "bold"))
        style.configure("TLabel", background=cls.BG, foreground=cls.TEXT)
        style.configure("Muted.TLabel", background=cls.BG, foreground=cls.MUTED_TEXT,
                         font=(cls.FONT_FAMILY, 9))
        style.configure("Heading.TLabel", background=cls.BG, foreground=cls.TEXT,
                         font=(cls.FONT_FAMILY, 18, "bold"))
        style.configure("SubHeading.TLabel", background=cls.BG, foreground=cls.TEXT,
                         font=(cls.FONT_FAMILY, 12, "bold"))
        style.configure("Card.TLabelframe", background=cls.SURFACE, bordercolor=cls.BORDER)
        style.configure("Card.TLabelframe.Label", background=cls.SURFACE, foreground=cls.TEXT,
                         font=(cls.FONT_FAMILY, 10, "bold"))
        style.configure("OnCard.TLabel", background=cls.SURFACE, foreground=cls.TEXT)
        style.configure("OnCardHeading.TLabel", background=cls.SURFACE, foreground=cls.TEXT,
                         font=(cls.FONT_FAMILY, 12, "bold"))
        style.configure("OnCardMuted.TLabel", background=cls.SURFACE, foreground=cls.MUTED_TEXT,
                         font=(cls.FONT_FAMILY, 9))
        style.configure("CardValue.TLabel", background=cls.SURFACE, foreground=cls.PRIMARY,
                         font=(cls.FONT_FAMILY, 20, "bold"))
        style.configure("CardTitle.TLabel", background=cls.SURFACE, foreground=cls.MUTED_TEXT,
                         font=(cls.FONT_FAMILY, 9))

        # ---- notebook / tabs ----
        style.configure("TNotebook", background=cls.BG, borderwidth=0, tabmargins=(6, 8, 6, 0))
        style.configure("TNotebook.Tab", background=cls.NEUTRAL, foreground=cls.MUTED_TEXT,
                         padding=(16, 9), font=(cls.FONT_FAMILY, 10, "bold"), borderwidth=0)
        style.map("TNotebook.Tab",
                  background=[("selected", cls.SURFACE), ("active", cls.NEUTRAL_HOVER)],
                  foreground=[("selected", cls.PRIMARY), ("active", cls.TEXT)])

        # ---- generic entry / combobox ----
        style.configure("TEntry", fieldbackground=cls.SURFACE, bordercolor=cls.BORDER,
                         lightcolor=cls.BORDER, darkcolor=cls.BORDER, padding=5)
        style.configure("TCombobox", fieldbackground=cls.SURFACE, bordercolor=cls.BORDER, padding=4)
        style.map("TCombobox", fieldbackground=[("readonly", cls.SURFACE)],
                  bordercolor=[("focus", cls.PRIMARY)])

        # ---- buttons: base + semantic variants, each with a real hover state ----
        style.configure("TButton", padding=(12, 7), font=(cls.FONT_FAMILY, 9, "bold"),
                         borderwidth=0)

        style.configure("Primary.TButton", background=cls.PRIMARY, foreground="white")
        style.map("Primary.TButton",
                  background=[("pressed", cls.PRIMARY_PRESSED), ("active", cls.PRIMARY_HOVER)],
                  foreground=[("disabled", cls.MUTED_TEXT)])

        style.configure("Success.TButton", background=cls.SUCCESS, foreground="white")
        style.map("Success.TButton",
                  background=[("pressed", "#0f6e3f"), ("active", cls.SUCCESS_HOVER)])

        style.configure("Danger.TButton", background=cls.DANGER, foreground="white")
        style.map("Danger.TButton",
                  background=[("pressed", "#932b25"), ("active", cls.DANGER_HOVER)])

        style.configure("Neutral.TButton", background=cls.NEUTRAL, foreground=cls.TEXT)
        style.map("Neutral.TButton",
                  background=[("pressed", "#cfd4e2"), ("active", cls.NEUTRAL_HOVER)])

        style.configure("Exit.TButton", background=cls.DANGER, foreground="white")
        style.map("Exit.TButton",
                  background=[("pressed", "#932b25"), ("active", cls.DANGER_HOVER)])

        style.configure("Ghost.TButton", background=cls.BG, foreground=cls.PRIMARY, padding=(8, 5))
        style.map("Ghost.TButton", background=[("active", cls.NEUTRAL_HOVER)])

        style.configure("Nav.TButton", background=cls.SURFACE, foreground=cls.PRIMARY,
                         font=(cls.FONT_FAMILY, 14, "bold"), padding=(10, 4))
        style.map("Nav.TButton", background=[("active", cls.NEUTRAL_HOVER)])

        # ---- treeview ----
        style.configure("Treeview", background=cls.SURFACE, fieldbackground=cls.SURFACE,
                         foreground=cls.TEXT, rowheight=26, borderwidth=0,
                         font=(cls.FONT_FAMILY, 9))
        style.configure("Treeview.Heading", background=cls.NEUTRAL, foreground=cls.TEXT,
                         font=(cls.FONT_FAMILY, 9, "bold"), padding=(6, 6), relief="flat")
        style.map("Treeview.Heading", background=[("active", cls.NEUTRAL_HOVER)])
        style.map("Treeview",
                  background=[("selected", cls.ROW_SELECT)],
                  foreground=[("selected", cls.TEXT)])

        return style

    # Kept as an alias so `theme.apply_theme(root)` call sites don't need to change.
    apply_theme = apply

    @classmethod
    def style_treeview_tags(cls, tree):
        """Apply the shared alternating-row / hover / status tag palette to a Treeview."""
        tree.tag_configure("oddrow", background=cls.ROW_ALT)
        tree.tag_configure("evenrow", background=cls.SURFACE)
        tree.tag_configure("hoverrow", background=cls.ROW_HOVER)
        for status, color in cls.STATUS_COLORS.items():
            tree.tag_configure(f"status_{status}", foreground=color,
                                font=(cls.FONT_FAMILY, 9, "bold"))
        for cond, color in cls.CONDITION_COLORS.items():
            tree.tag_configure(f"cond_{cond}", foreground=color,
                                font=(cls.FONT_FAMILY, 9, "bold"))


# --------------------------------------------------------------------------
# Backward-compatible module-level names.
#
# The rest of the app (main.py, widgets.py, id_scanner.py) refers to colours
# and helpers as `theme.BG`, `theme.apply_theme(root)`, etc. Rather than
# rewrite every one of those call sites, the module keeps exposing the same
# names - they just delegate to `AppTheme` now instead of being independent
# globals, so there is a single, real source of truth behind them.
# --------------------------------------------------------------------------
BG = AppTheme.BG
SURFACE = AppTheme.SURFACE
BORDER = AppTheme.BORDER
TEXT = AppTheme.TEXT
MUTED_TEXT = AppTheme.MUTED_TEXT

PRIMARY = AppTheme.PRIMARY
PRIMARY_HOVER = AppTheme.PRIMARY_HOVER
PRIMARY_PRESSED = AppTheme.PRIMARY_PRESSED

SUCCESS = AppTheme.SUCCESS
SUCCESS_HOVER = AppTheme.SUCCESS_HOVER

DANGER = AppTheme.DANGER
DANGER_HOVER = AppTheme.DANGER_HOVER

NEUTRAL = AppTheme.NEUTRAL
NEUTRAL_HOVER = AppTheme.NEUTRAL_HOVER

ROW_ALT = AppTheme.ROW_ALT
ROW_HOVER = AppTheme.ROW_HOVER
ROW_SELECT = AppTheme.ROW_SELECT

SIDEBAR_BG = AppTheme.SIDEBAR_BG
SIDEBAR_BG_ACTIVE = AppTheme.SIDEBAR_BG_ACTIVE
SIDEBAR_BG_HOVER = AppTheme.SIDEBAR_BG_HOVER
SIDEBAR_TEXT = AppTheme.SIDEBAR_TEXT
SIDEBAR_TEXT_ACTIVE = AppTheme.SIDEBAR_TEXT_ACTIVE
SIDEBAR_TEXT_MUTED = AppTheme.SIDEBAR_TEXT_MUTED
SIDEBAR_ACCENT = AppTheme.SIDEBAR_ACCENT
SHADOW = AppTheme.SHADOW
TOPBAR_BG = AppTheme.TOPBAR_BG

STATUS_COLORS = AppTheme.STATUS_COLORS
CONDITION_COLORS = AppTheme.CONDITION_COLORS
STAT_ACCENTS = AppTheme.STAT_ACCENTS
FONT_FAMILY = AppTheme.FONT_FAMILY

apply_theme = AppTheme.apply
style_treeview_tags = AppTheme.style_treeview_tags
