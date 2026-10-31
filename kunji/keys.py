"""Keyboard layout and modifier logic. No GTK here, so it is easy to unit-test.

Key codes are Linux evdev codes (linux/input-event-codes.h). Every typing
backend speaks them, so the keyboard behaves exactly like a real one:
Ctrl+C, Alt+Tab, Super, F-keys and held keys that auto-repeat all work.
"""

# --- evdev codes -----------------------------------------------------------
ESC, BACKSPACE, TAB, ENTER, SPACE = 1, 14, 15, 28, 57
LCTRL, LSHIFT, RSHIFT, LALT, RCTRL, RALT, LMETA, MENU = 29, 42, 54, 56, 97, 100, 125, 127
CAPSLOCK, NUMLOCK, SCROLLLOCK, SYSRQ, PAUSE = 58, 69, 70, 99, 119
HOME, UP, PAGEUP, LEFT, RIGHT, END, DOWN, PAGEDOWN, INSERT, DELETE = 102, 103, 104, 105, 106, 107, 108, 109, 110, 111
F_KEYS = [59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 87, 88]  # F1..F12
KP = {"7": 71, "8": 72, "9": 73, "-": 74, "4": 75, "5": 76, "6": 77, "+": 78,
      "1": 79, "2": 80, "3": 81, "0": 82, ".": 83, "*": 55, "/": 98, "enter": 96}

# (code, normal label, shifted label) for keys whose label follows Shift.
NUMBER_ROW = [(41, "`", "~"), (2, "1", "!"), (3, "2", "@"), (4, "3", "#"), (5, "4", "$"),
              (6, "5", "%"), (7, "6", "^"), (8, "7", "&"), (9, "8", "*"), (10, "9", "("),
              (11, "0", ")"), (12, "-", "_"), (13, "=", "+")]
LETTERS = {c: i for i, c in enumerate("qwertyuiop", 16)}
LETTERS.update({c: i for i, c in enumerate("asdfghjkl", 30)})
LETTERS.update({c: i for i, c in enumerate("zxcvbnm", 44)})
PUNCT = {26: ("[", "{"), 27: ("]", "}"), 43: ("\\", "|"), 39: (";", ":"), 40: ("'", '"'),
         51: (",", "<"), 52: (".", ">"), 53: ("/", "?")}

MODIFIERS = {"shift": LSHIFT, "rshift": RSHIFT, "ctrl": LCTRL, "rctrl": RCTRL,
             "alt": LALT, "altgr": RALT, "super": LMETA}
# Left and right versions of a modifier share one on/off state, like Windows.
MOD_GROUP = {"shift": "shift", "rshift": "shift", "ctrl": "ctrl", "rctrl": "ctrl",
             "alt": "alt", "altgr": "altgr", "super": "super", "fn": "fn"}


def K(code, label, w=1.0, kind="key", **kw):
    return dict(code=code, label=label, w=w, kind=kind, **kw)


def letter(c):
    return K(LETTERS[c], c, kind="letter")


def shifted(code, lo, hi):
    return K(code, lo, kind="shifted", shift_label=hi)


def main_rows():
    """The main block: 5 rows, each 16 key-units wide (like Windows On-Screen Keyboard)."""
    r0 = [K(ESC, "Esc")] + [dict(shifted(c, lo, hi), fkey=F_KEYS[i - 1] if 1 <= i <= 12 else None)
                             for i, (c, lo, hi) in enumerate(NUMBER_ROW)]
    r0 += [K(BACKSPACE, "⌫", 2.0, repeat=True)]
    r1 = [K(TAB, "Tab ⇥", 2.0)] + [letter(c) for c in "qwertyuiop"]
    r1 += [shifted(26, *PUNCT[26]), shifted(27, *PUNCT[27]), dict(shifted(43, *PUNCT[43]), w=2.0)]
    r2 = [K(CAPSLOCK, "Caps", 2.25, "caps")] + [letter(c) for c in "asdfghjkl"]
    r2 += [shifted(39, *PUNCT[39]), shifted(40, *PUNCT[40]), K(ENTER, "Enter ↵", 2.75)]
    r3 = [K(LSHIFT, "Shift ⇧", 2.75, "mod", mod="shift")] + [letter(c) for c in "zxcvbnm"]
    r3 += [shifted(c, *PUNCT[c]) for c in (51, 52, 53)]
    r3 += [K(UP, "↑"), K(RSHIFT, "Shift ⇧", 2.25, "mod", mod="rshift")]
    r4 = [K(None, "Fn", 1.0, "mod", mod="fn"), K(LCTRL, "Ctrl", 1.25, "mod", mod="ctrl"),
          K(LMETA, "⊞", 1.25, "mod", mod="super", tip="Super (Windows key)"),
          K(LALT, "Alt", 1.25, "mod", mod="alt"), K(SPACE, "", 5.25),
          K(RALT, "AltGr", 1.0, "mod", mod="altgr"), K(RCTRL, "Ctrl", 1.0, "mod", mod="rctrl"),
          K(LEFT, "←"), K(DOWN, "↓"), K(RIGHT, "→"), K(MENU, "☰", tip="Menu key")]
    return [r0, r1, r2, r3, r4]


def nav_rows():
    """Two columns of editing keys, to the right of the main block."""
    return [[K(HOME, "Home"), K(PAGEUP, "PgUp")],
            [K(END, "End"), K(PAGEDOWN, "PgDn")],
            [K(INSERT, "Ins"), K(DELETE, "Del")],
            [K(SYSRQ, "PrtScn"), K(SCROLLLOCK, "ScrLk")],
            [K(PAUSE, "Pause")]]


TOOLS = ["numpad", "options", "dock", "fade", "hide"]


def numpad_rows():
    """Number pad: list of (row, col, rowspan, colspan, key) in key units."""
    nl = [("7", "Home"), ("8", "↑"), ("9", "PgUp"), ("4", "←"), ("5", ""), ("6", "→"),
          ("1", "End"), ("2", "↓"), ("3", "PgDn"), ("0", "Ins"), (".", "Del")]
    k = {d: K(KP[d], d, kind="kp", nav_label=n) for d, n in nl}
    return [(0, 0, 1, 1, K(NUMLOCK, "NumLk", kind="numlock")),
            (0, 1, 1, 1, K(KP["/"], "/")), (0, 2, 1, 1, K(KP["*"], "*")), (0, 3, 1, 1, K(KP["-"], "-")),
            (1, 0, 1, 1, k["7"]), (1, 1, 1, 1, k["8"]), (1, 2, 1, 1, k["9"]), (1, 3, 2, 1, K(KP["+"], "+")),
            (2, 0, 1, 1, k["4"]), (2, 1, 1, 1, k["5"]), (2, 2, 1, 1, k["6"]),
            (3, 0, 1, 1, k["1"]), (3, 1, 1, 1, k["2"]), (3, 2, 1, 1, k["3"]), (3, 3, 2, 1, K(KP["enter"], "Enter")),
            (4, 0, 1, 2, k["0"]), (4, 2, 1, 1, k["."])]


def label_for(key, st):
    """What a key shows right now, given the keyboard state."""
    kind = key["kind"]
    if key.get("fkey") and st.active("fn"):
        return "F%d" % (F_KEYS.index(key["fkey"]) + 1)
    if kind == "letter":
        return key["label"].upper() if st.active("shift") != st.caps else key["label"]
    if kind == "shifted":
        return key["shift_label"] if st.active("shift") else key["label"]
    if kind == "kp":
        return key["label"] if st.numlock else key["nav_label"]
    return key["label"]


class State:
    """Sticky modifiers, like Windows: one click = for the next key only,
    a second click = locked on, a third click = off."""

    OFF, LATCHED, LOCKED = 0, 1, 2

    def __init__(self):
        self.mods = {g: self.OFF for g in set(MOD_GROUP.values())}
        self.caps = False
        self.numlock = True

    def active(self, group):
        return self.mods[group] != self.OFF

    def click_mod(self, name):
        g = MOD_GROUP[name]
        self.mods[g] = (self.mods[g] + 1) % 3
        return self.mods[g]

    def held_codes(self):
        """evdev codes of the modifiers that should be held around the next key."""
        out = []
        for name in ("ctrl", "super", "alt", "altgr", "shift"):
            if self.mods[MOD_GROUP[name]] != self.OFF:
                out.append(MODIFIERS[name])
        return out

    def key_code(self, key):
        """The code a normal key sends (number row becomes F1-F12 while Fn is on)."""
        if key.get("fkey") and self.active("fn"):
            return key["fkey"]
        return key["code"]

    def after_key(self):
        """A normal key was pressed: drop latched (one-shot) modifiers. Returns True if any changed."""
        changed = False
        for g, v in self.mods.items():
            if v == self.LATCHED:
                self.mods[g] = self.OFF
                changed = True
        return changed
