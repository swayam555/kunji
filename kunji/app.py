"""The on-screen keyboard window (GTK 3, runs through XWayland on GNOME Wayland).

The window never takes keyboard focus, so whatever app you were typing in keeps
the focus while you click keys here.
"""
import json
import os
import shutil
import subprocess
import sys
import wave

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from . import __version__, backend, config, keys, screenshot  # noqa: E402

APP_ID = "org.kunji.Keyboard"
SHORTCUT = "Ctrl+Super+O"
HERE = os.path.dirname(os.path.abspath(__file__))
DEBUG = bool(os.environ.get("KUNJI_DEBUG"))

CSS = """
window.kunji { background-color: #1c1c1e; }
window.kunji.light { background-color: #e9e9ec; }
.kbtitle { padding: 2px 6px 0 10px; }
.kbtitle label.title { color: #b8b8bd; font-weight: 600; }
.light .kbtitle label.title { color: #444; }
button.key, button.tool, button.winbtn {
  background-image: none; background-color: #2e2e31; color: #f2f2f5;
  border: 1px solid #3a3a3e; border-radius: 6px; box-shadow: none; text-shadow: none;
  padding: 0; margin: 0; min-height: 0; min-width: 0; -gtk-icon-shadow: none;
}
.light button.key, .light button.tool, .light button.winbtn {
  background-color: #ffffff; color: #1d1d1f; border-color: #c9c9ce;
}
button.key.special, button.tool { background-color: #252528; color: #c9c9d0; }
.light button.key.special, .light button.tool { background-color: #f3f3f5; color: #333; }
button.key:hover, button.tool:hover, button.winbtn:hover { background-color: #3d3d42; }
.light button.key:hover, .light button.tool:hover { background-color: #dde7f5; }
button.key:active, button.key.down, button.tool:active { background-color: #0a64c2; color: #fff; }
button.key.latched, button.tool.on { background-color: #0a64c2; color: #fff; border-color: #3d8de0; }
button.key.locked { background-color: #0a4f99; color: #fff; border: 2px solid #7fbcff; }
button.key.hovering { border: 2px solid #f0b400; }
button.winbtn { background-color: transparent; border: none; color: #b8b8bd; }
button.winbtn:hover { background-color: #3d3d42; }
button.winbtn.close:hover { background-color: #c42b1c; color: white; }
.grip { color: #6b6b70; }
.options label, .options checkbutton, .options radiobutton { color: #e6e6ea; }
.light .options label, .light .options checkbutton, .light .options radiobutton { color: #1d1d1f; }
"""


def make_click_sound():
    """A short soft tick, written once to ~/.cache/kunji/click.wav."""
    d = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "kunji")
    p = os.path.join(d, "click.wav")
    if not os.path.exists(p):
        import math
        import random
        os.makedirs(d, exist_ok=True)
        rate, n = 44100, 900
        rnd = random.Random(7)
        frames = bytearray()
        for i in range(n):
            env = math.exp(-i / 120.0)
            v = (0.55 * math.sin(2 * math.pi * 2400 * i / rate) + 0.45 * (rnd.random() * 2 - 1)) * env
            frames += int(v * 9000).to_bytes(2, "little", signed=True)
        with wave.open(p, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(bytes(frames))
    return p


class KeyboardWindow(Gtk.Window):
    def __init__(self, app, sender):
        super().__init__(application=app, title="Kunji On-Screen Keyboard")
        self.app, self.sender, self.cfg = app, sender, config.load()
        self.state = keys.State()
        self.keys = []          # (button, key) for every real key
        self.tools = {}         # name -> button
        self.held = {}          # button -> codes held down right now
        self.hover_timer = None
        self.idle_timer = None
        self.font_px = 0
        self.undocked_geometry = None
        self.sound = None
        self.options_panel = None
        self.shot = None        # a screenshot in progress: {"mode", "restore"}
        self.last_shot = None   # result of the last one (shown in the test dump)

        self.set_decorated(False)
        self.set_accept_focus(False)      # the whole point: never steal focus
        self.set_focus_on_map(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_icon_name("kunji")
        self.get_style_context().add_class("kunji")
        if self.cfg["theme"] == "light":
            self.get_style_context().add_class("light")

        self.css = Gtk.CssProvider()
        self.css.load_from_data(CSS.encode())
        self.font_css = Gtk.CssProvider()
        screen = Gdk.Screen.get_default()
        Gtk.StyleContext.add_provider_for_screen(screen, self.css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        Gtk.StyleContext.add_provider_for_screen(screen, self.font_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.pack_start(self._titlebar(), False, False, 0)
        self.overlay = Gtk.Overlay()
        outer.pack_start(self.overlay, True, True, 0)
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120)
        self.overlay.add(self.stack)
        self.add(outer)
        self.grid = None
        self._build_grid()

        grip = Gtk.EventBox(halign=Gtk.Align.END, valign=Gtk.Align.END)
        gl = Gtk.Label(label="◢")
        gl.get_style_context().add_class("grip")
        grip.add(gl)
        grip.add_events(Gdk.EventMask.BUTTON_MOTION_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK)
        grip.connect("button-press-event", self._on_grip)
        grip.connect("motion-notify-event", self._on_drag_motion)
        grip.connect("button-release-event", self._on_drag_end)
        grip.connect("realize", lambda w: w.get_window().set_cursor(
            Gdk.Cursor.new_from_name(w.get_display(), "se-resize")))
        self.overlay.add_overlay(grip)

        self.connect("delete-event", lambda *a: self.app.quit_keyboard() or True)
        self.connect("configure-event", self._on_configure)
        self._place()
        if self.cfg["faded"]:
            self.set_opacity(self.cfg["fade_opacity"])
        self._refresh()
        if os.environ.get("KUNJI_TEST_DUMP"):
            GLib.timeout_add(150, self._dump)

    # ---------- layout ----------
    def _titlebar(self):
        bar = Gtk.EventBox()
        box = Gtk.Box(spacing=2)
        box.get_style_context().add_class("kbtitle")
        title = Gtk.Label(label="⌨  Kunji — On-Screen Keyboard", xalign=0)
        title.get_style_context().add_class("title")
        box.pack_start(title, True, True, 0)
        for name, text, tip, cb in (("close", "✕", "Close the keyboard", lambda *_: self.app.quit_keyboard()),
                                    ("hide", "—", "Hide (click the Kunji icon or press %s to bring it back)" % SHORTCUT,
                                     lambda *_: self.hide_keyboard())):
            b = Gtk.Button(label=text, tooltip_text=tip, focus_on_click=False, can_focus=False)
            b.get_style_context().add_class("winbtn")
            b.get_style_context().add_class(name)
            b.set_size_request(38, 26)
            b.connect("clicked", cb)
            self.tools["win-" + name] = b
            box.pack_end(b, False, False, 0)
        bar.add(box)
        bar.add_events(Gdk.EventMask.BUTTON_MOTION_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK)
        bar.connect("button-press-event", self._on_title_press)
        bar.connect("motion-notify-event", self._on_drag_motion)
        bar.connect("button-release-event", self._on_drag_end)
        bar.connect("realize", lambda w: w.get_window().set_cursor(
            Gdk.Cursor.new_from_name(w.get_display(), "move")))
        self.titlebar = bar
        return bar

    def _build_grid(self):
        """One homogeneous grid in quarter-key columns, so every key lines up."""
        if self.grid:
            self.stack.remove(self.grid)
        self.keys, self.held = [], {}
        g = Gtk.Grid(column_homogeneous=True, row_homogeneous=True, column_spacing=4, row_spacing=4)
        g.set_margin_start(8); g.set_margin_end(8); g.set_margin_bottom(8); g.set_margin_top(4)
        Q = 4  # columns per key unit
        for r, row in enumerate(keys.main_rows()):
            col = 0
            for key in row:
                span = int(round(key["w"] * Q))
                g.attach(self._key_button(key), col, r, span, 1)
                col += span
        x = 16 * Q + 1  # leave a small gap column
        g.attach(Gtk.Box(), 16 * Q, 0, 1, 1)
        for r, row in enumerate(keys.nav_rows()):
            for c, key in enumerate(row):
                g.attach(self._key_button(key), x + c * Q, r, Q, 1)
        x += 2 * Q + 1
        g.attach(Gtk.Box(), x - 1, 0, 1, 1)
        tool_info = {"numpad": ("NumPad", "Show or hide the number pad"),
                     "options": ("Options", "Settings"),
                     "dock": ("Dock", "Stick the keyboard to the bottom of the screen"),
                     "fade": ("Fade", "Make the keyboard see-through"),
                     "hide": ("Hide", "Hide (bring it back with the Kunji icon or %s)" % SHORTCUT)}
        for r, name in enumerate(keys.TOOLS):
            text, tip = tool_info[name]
            b = Gtk.Button(focus_on_click=False, can_focus=False, tooltip_text=tip)
            b.add(Gtk.Label(label=text))
            b.get_style_context().add_class("tool")
            b.connect("clicked", self._on_tool, name)
            self.tools[name] = b
            g.attach(b, x, r, Q + 1, 1)
        if self.cfg["numpad"]:
            x += Q + 2
            g.attach(Gtk.Box(), x - 1, 0, 1, 1)
            for (r, c, rs, cs, key) in keys.numpad_rows():
                g.attach(self._key_button(key), x + c * Q, r, cs * Q, rs)
        g.connect("size-allocate", self._on_grid_size)
        self.grid = g
        self.stack.add_named(g, "keys")
        g.show_all()
        if not self.options_panel:
            self.stack.set_visible_child(g)

    def _key_button(self, key):
        b = Gtk.Button(focus_on_click=False, can_focus=False)
        lab = Gtk.Label(ellipsize=Pango.EllipsizeMode.END)
        b.add(lab)
        sc = b.get_style_context()
        sc.add_class("key")
        if key["kind"] not in ("letter", "shifted", "kp") and key["code"] not in (keys.SPACE,):
            sc.add_class("special")
        if len(key["label"]) > 2 and key["kind"] in ("key", "numlock"):
            lab.get_style_context().add_class("small")
        if key.get("tip"):
            b.set_tooltip_text(key["tip"])
        b.connect("button-press-event", self._on_press, key)
        b.connect("button-release-event", self._on_release, key)
        b.connect("enter-notify-event", self._on_enter, key)
        b.connect("leave-notify-event", self._on_leave)
        self.keys.append((b, key))
        return b

    def _on_grid_size(self, grid, alloc):
        units = 16 + 2 + 1.25 + 0.75 + (4.5 if self.cfg["numpad"] else 0)
        px = max(8, min(40, int(alloc.height / 5 * 0.36), int(alloc.width / units * 0.36)))
        if abs(px - self.font_px) >= 1:
            self.font_px = px
            css = "button.key label, button.tool label { font-size: %dpx; } " \
                  "button.key label.small, button.tool label { font-size: %dpx; }" % (px, max(8, int(px * 0.62)))
            GLib.idle_add(lambda: self.font_css.load_from_data(css.encode()) and False)

    def _place(self):
        geo = self.cfg.get("geometry")
        mon = self._workarea()
        if geo and mon and self._fits(geo, mon):
            x, y, w, h = geo
        else:
            w = int(min(1180, mon.width * 0.78)) if mon else 1000
            if self.cfg["numpad"]:
                w = int(min(mon.width * 0.95 if mon else 1300, w * 1.22))
            h = int(w * 0.33)
            x = (mon.x + (mon.width - w) // 2) if mon else 100
            y = (mon.y + mon.height - h - 24) if mon else 400
        self.set_default_size(w, h)
        self.resize(w, h)
        self.move(x, y)
        if self.cfg["docked"]:
            GLib.idle_add(lambda: self._dock(True) and False)

    @staticmethod
    def _fits(geo, mon):
        x, y, w, h = geo
        return w >= 300 and h >= 100 and mon.x - 50 <= x <= mon.x + mon.width - 100 \
            and mon.y - 20 <= y <= mon.y + mon.height - 60

    def _workarea(self):
        d = Gdk.Display.get_default()
        gw = self.get_window()
        m = d.get_monitor_at_window(gw) if gw else (d.get_primary_monitor() or d.get_monitor(0))
        return m.get_workarea() if m else None

    # ---------- typing ----------
    def _send(self, code, down):
        if not self.sender:
            return
        if DEBUG:
            print("kunji: key %s %s" % (code, "down" if down else "up"), file=sys.stderr, flush=True)
        try:
            self.sender.key(code, down)
        except Exception as e:
            print("kunji: could not send key:", e, file=sys.stderr)

    def _tap(self, codes):
        for c in codes:
            self._send(c, True)
        for c in reversed(codes):
            self._send(c, False)
        self._schedule_idle()

    def _schedule_idle(self):
        if self.idle_timer:
            GLib.source_remove(self.idle_timer)
        self.idle_timer = GLib.timeout_add(2500, self._go_idle)

    def _go_idle(self):
        self.idle_timer = None
        if not self.held and self.sender:
            self.sender.idle()
        return False

    def _click(self):
        if not self.cfg["click_sound"]:
            return
        player = shutil.which("pw-play") or shutil.which("paplay")
        if player:
            self.sound = self.sound or make_click_sound()
            subprocess.Popen([player, self.sound], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _activate_down(self, button, key):
        """A key goes down (mouse press, touch, or hover)."""
        kind = key["kind"]
        self._click()
        if kind == "mod":
            name = key["mod"]
            g = keys.MOD_GROUP[name]
            if g == "super" and self.state.mods["super"] == keys.State.LATCHED:
                # clicking ⊞ twice = a plain Super press (opens Activities, like the Start menu)
                self.state.mods["super"] = keys.State.OFF
                self._tap([keys.LMETA])
            else:
                self.state.click_mod(name)
                if g == "super" and self.state.mods["super"] == keys.State.LOCKED:
                    self.state.mods["super"] = keys.State.OFF
            self._refresh()
            return
        if kind == "caps":
            self.state.caps = not self.state.caps
            self._tap([keys.CAPSLOCK])
            self._refresh()
            return
        if kind == "numlock":
            self.state.numlock = not self.state.numlock
            self._tap([keys.NUMLOCK])
            self._refresh()
            return
        if key["code"] == keys.SYSRQ and not self.state.active("alt") and not self.state.active("ctrl"):
            # PrtScn: take the screenshot ourselves so the keyboard is not in it.
            # Shift+PrtScn = the whole screen at once; Alt+PrtScn (one window) goes to GNOME as usual.
            mode = "screen" if self.state.active("shift") else "area"
            if self.state.after_key():
                self._refresh()
            GLib.idle_add(lambda: self.take_screenshot(mode) and False)
            return
        codes = self.state.held_codes() + [self.state.key_code(key)]
        if codes[-1] is None:
            return
        for c in codes:
            self._send(c, True)
        self.held[button] = codes
        button.get_style_context().add_class("down")

    def _activate_up(self, button):
        codes = self.held.pop(button, None)
        button.get_style_context().remove_class("down")
        if not codes:
            return
        for c in reversed(codes):
            self._send(c, False)
        if self.state.after_key():
            self._refresh()
        self._schedule_idle()

    def _on_press(self, button, ev, key):
        if ev.button != 1 or ev.type != Gdk.EventType.BUTTON_PRESS:
            return ev.type in (Gdk.EventType._2BUTTON_PRESS, Gdk.EventType._3BUTTON_PRESS)
        self._cancel_hover(button)
        self._activate_down(button, key)
        return False

    def _on_release(self, button, ev, key):
        if ev.button == 1:
            self._activate_up(button)
        return False

    # hover typing (Windows: Options → "Hover over keys")
    def _on_enter(self, button, ev, key):
        if not self.cfg["hover_typing"] or ev.mode != Gdk.CrossingMode.NORMAL:
            return False
        self._cancel_hover()
        button.get_style_context().add_class("hovering")

        def fire():
            self.hover_timer = None
            button.get_style_context().remove_class("hovering")
            self._activate_down(button, key)
            GLib.timeout_add(40, lambda: self._activate_up(button) and False)
            return False
        self.hover_timer = (GLib.timeout_add(int(self.cfg["hover_delay_ms"]), fire), button)
        return False

    def _on_leave(self, button, ev):
        self._cancel_hover()
        return False

    def _cancel_hover(self, *_):
        if self.hover_timer:
            GLib.source_remove(self.hover_timer[0])
            self.hover_timer[1].get_style_context().remove_class("hovering")
            self.hover_timer = None

    def _refresh(self):
        st = self.state
        for b, key in self.keys:
            b.get_child().set_label(keys.label_for(key, st) or " ")
            sc = b.get_style_context()
            on = False
            if key["kind"] == "mod":
                v = st.mods[keys.MOD_GROUP[key["mod"]]]
                on = v != st.OFF
                (sc.add_class if v == st.LOCKED else sc.remove_class)("locked")
            elif key["kind"] == "caps":
                on = st.caps
            elif key["kind"] == "numlock":
                on = st.numlock
            (sc.add_class if on else sc.remove_class)("latched")
        for name, flag in (("numpad", self.cfg["numpad"]), ("fade", self.cfg["faded"]),
                           ("dock", self.cfg["docked"]), ("options", bool(self.options_panel))):
            if name in self.tools:
                (self.tools[name].get_style_context().add_class if flag
                 else self.tools[name].get_style_context().remove_class)("on")

    # ---------- window tools ----------
    def _on_tool(self, button, name):
        self._click()
        if name == "numpad":
            self.toggle_numpad()
        elif name == "fade":
            self.cfg["faded"] = not self.cfg["faded"]
            self.set_opacity(self.cfg["fade_opacity"] if self.cfg["faded"] else 1.0)
        elif name == "dock":
            self._dock(not self.cfg["docked"])
        elif name == "options":
            self.open_options()
        elif name == "hide":
            self.hide_keyboard()
        self._refresh()
        config.save(self.cfg)

    def toggle_numpad(self):
        self.cfg["numpad"] = not self.cfg["numpad"]
        w, h = self.get_size()
        self._build_grid()
        if not self.cfg["docked"]:
            mon = self._workarea()
            nw = int(w * 1.22) if self.cfg["numpad"] else int(w / 1.22)
            self.resize(min(nw, mon.width) if mon else nw, h)
            if mon:  # keep the whole keyboard on screen
                x, y = self.get_position()
                nx = max(mon.x, min(x, mon.x + mon.width - min(nw, mon.width)))
                if nx != x:
                    self.move(nx, y)
        self._refresh()
        config.save(self.cfg)

    def _dock(self, on):
        mon = self._workarea()
        if not mon:
            return
        if on:
            if not self.cfg["docked"] or not self.undocked_geometry:
                x, y = self.get_position()
                self.undocked_geometry = [x, y, *self.get_size()]
            h = max(self.get_size()[1], int(mon.width * 0.26 if mon.width < 1400 else 330))
            h = min(h, int(mon.height * 0.45))
            self.resize(mon.width, h)
            self.move(mon.x, mon.y + mon.height - h)
        elif self.undocked_geometry:
            x, y, w, h = self.undocked_geometry
            self.resize(w, h)
            self.move(x, y)
        self.cfg["docked"] = on
        self._refresh()

    def _on_title_press(self, w, ev):
        if ev.button == 1 and ev.type == Gdk.EventType.BUTTON_PRESS:
            # Move the window ourselves: GNOME's own window-move would take keyboard
            # focus away from the app you are typing in.
            x, y = self.get_position()
            if self.cfg["docked"] and self.undocked_geometry:
                w, h = self.undocked_geometry[2:]
                self.cfg["docked"] = False
                self.resize(w, h)
                x, y = int(ev.x_root - w / 2), int(ev.y_root - 14)
                self.move(x, y)
                self._refresh()
            self.drag = ("move", ev.x_root - x, ev.y_root - y)
        return True

    def _on_grip(self, w, ev):
        if ev.button == 1:
            self.drag = ("resize", ev.x_root, ev.y_root, *self.get_size())
        return True

    def _on_drag_motion(self, w, ev):
        d = getattr(self, "drag", None)
        if not d:
            return False
        if d[0] == "move":
            self.move(int(ev.x_root - d[1]), int(ev.y_root - d[2]))
        else:
            self.resize(max(420, int(d[3] + ev.x_root - d[1])), max(150, int(d[4] + ev.y_root - d[2])))
        return True

    def _on_drag_end(self, w, ev):
        if getattr(self, "drag", None):
            self.drag = None
            config.save(self.cfg)
        return True

    def _on_configure(self, *_):
        if not self.cfg["docked"]:
            x, y = self.get_position()
            w, h = self.get_size()
            self.cfg["geometry"] = [x, y, w, h]
        return False

    def hide_keyboard(self):
        self._release_all()
        self.saved_pos = self.get_position()
        config.save(self.cfg)
        self.hide()

    def show_keyboard(self):
        if self.get_visible():
            return
        self.show_all()
        if getattr(self, "saved_pos", None):
            self.move(*self.saved_pos)
        self.set_keep_above(True)

    # ---------- screenshots without the keyboard in them ----------
    def take_screenshot(self, mode="area"):
        if self.shot:
            return
        self.shot = {"mode": mode, "restore": self.get_visible()}
        if self.shot["restore"]:
            self.hide_keyboard()
        # let the compositor draw a frame without the keyboard before GNOME grabs the screen
        GLib.timeout_add(screenshot.HIDE_DELAY_MS, self._shoot)

    def _shoot(self):
        screenshot.take(self.shot["mode"], self._shot_done)
        return False

    def _shot_done(self, ok, where, err):
        restore = self.shot["restore"]
        self.last_shot = {"mode": self.shot["mode"], "ok": ok, "where": where, "error": err}
        self.shot = None
        if err and err != "cancelled":
            screenshot.log("screenshot failed: " + err)
        if restore:
            self.show_keyboard()

    def toggle(self):
        if self.get_visible():
            self.hide_keyboard()
        else:
            self.show_keyboard()

    def _release_all(self):
        for b in list(self.held):
            self._activate_up(b)
        if self.sender:
            self.sender.idle()

    # ---------- options ----------
    def open_options(self):
        """Options show inside the keyboard window, in place of the keys (click Options again or Done to go back)."""
        if self.options_panel:
            self.close_options()
            return
        from .options import OptionsPanel
        self.options_panel = OptionsPanel(self)
        self.stack.add_named(self.options_panel, "options")
        self.options_panel.show_all()
        self.stack.set_visible_child(self.options_panel)
        self._refresh()

    def close_options(self):
        if self.options_panel:
            self.stack.set_visible_child(self.grid)
            self.options_panel.destroy()
            self.options_panel = None
        self._refresh()

    def apply_options(self, rebuild=False):
        sc = self.get_style_context()
        (sc.add_class if self.cfg["theme"] == "light" else sc.remove_class)("light")
        if self.cfg["faded"]:
            self.set_opacity(self.cfg["fade_opacity"])
        if rebuild:
            self._build_grid()
        self._refresh()
        config.save(self.cfg)

    # ---------- tests ----------
    def _dump(self):
        """Writes key positions (screen coordinates) and state for the end-to-end tests."""
        out = {"visible": self.get_visible(), "backend": getattr(self.sender, "name", None),
               "opacity": self.get_opacity(), "cfg": self.cfg, "keys": {}, "tools": {},
               "mods": self.state.mods, "caps": self.state.caps, "numlock": self.state.numlock,
               "options_open": bool(self.options_panel), "shot": self.last_shot,
               "shooting": bool(self.shot)}
        gw = self.get_window()
        if gw and self.get_visible():
            ox, oy = gw.get_origin()[1:]
            out["window"] = [ox, oy, *self.get_size()]

            def rect(w):
                a = w.get_allocation()
                xy = w.translate_coordinates(self, 0, 0) if w.is_drawable() else None
                return [ox + xy[0], oy + xy[1], a.width, a.height] if xy else None
            for b, key in self.keys:
                if not b.is_drawable():
                    continue
                kid = key.get("mod") or (str(key["code"]) if key["code"] else key["label"])
                if key["kind"] == "kp":
                    kid = "kp" + key["label"]
                out["keys"].setdefault(kid, rect(b))
                out["keys"].setdefault("label:" + b.get_child().get_label(), rect(b))
            for name, b in self.tools.items():
                if rect(b):
                    out["tools"][name] = rect(b)
            out["titlebar"] = rect(self.titlebar)
            if self.options_panel:
                out["options"] = {k: rect(w) for k, w in self.options_panel.widgets.items() if rect(w)}
        p = os.environ["KUNJI_TEST_DUMP"]
        with open(p + ".tmp", "w") as f:
            json.dump(out, f)
        os.replace(p + ".tmp", p)
        return True


class KunjiApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = None
        self.sender = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.sender = backend.pick()
        if not self.sender:
            print("kunji: no way to type found. Run ./install.sh --uinput, or use GNOME / X11.", file=sys.stderr)

    def do_command_line(self, cmd):
        args = cmd.get_arguments()[1:]
        action = args[0] if args else "toggle"
        if action in ("--version", "-v"):
            cmd.print_literal("kunji %s\n" % __version__)
            return 0
        if action in ("--help", "-h"):
            cmd.print_literal("usage: kunji [--toggle | --show | --hide | --quit | --screenshot[=screen] | --version]\n"
                              "With no option, the keyboard is shown, or hidden if it is already open.\n"
                              "--screenshot hides the keyboard and opens GNOME's screenshot tool; the keyboard\n"
                              "comes back after the shot. --screenshot=screen captures the whole screen at once.\n")
            return 0
        if action == "--quit":
            self.quit_keyboard()
            return 0
        if action.startswith("--screenshot"):
            mode = action.partition("=")[2] or (args[1] if len(args) > 1 else "area")
            if mode not in screenshot.MODES:
                cmd.printerr_literal("kunji: --screenshot takes 'area' or 'screen'\n")
                return 2
            if self.win:
                self.win.take_screenshot(mode)
            else:
                self.shoot_without_window(mode)
            return 0
        if not self.win:
            if action == "--hide":
                return 0
            self.win = KeyboardWindow(self, self.sender)
            self.win.show_all()
            self.win.set_keep_above(True)
            return 0
        if action == "--show":
            self.win.show_keyboard()
        elif action == "--hide":
            self.win.hide_keyboard()
        else:
            self.win.toggle()
        return 0

    def shoot_without_window(self, mode):
        """The keyboard isn't open: just take the screenshot, then exit."""
        if getattr(self, "shooting", False):
            return
        self.shooting = True
        self.hold()

        def done(ok, where, err):
            self.shooting = False
            if err and err != "cancelled":
                screenshot.log("screenshot failed: " + err)
            self.release()
        screenshot.take(mode, done)

    def quit_keyboard(self):
        if self.win:
            self.win._release_all()
            config.save(self.win.cfg)
            self.win.destroy()
            self.win = None
        if self.sender:
            self.sender.close()
            self.sender = None
        self.quit()


def main(argv=None):
    GLib.set_prgname("kunji")
    Gdk.set_program_class("Kunji-keyboard")
    return KunjiApp().run(argv if argv is not None else sys.argv)
