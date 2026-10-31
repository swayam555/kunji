"""The Options page. It lives inside the keyboard window (in place of the keys),
because the keyboard never takes focus and a separate window would open behind it.
Everything here works with clicks only."""
import os

from gi.repository import Gtk

from . import __version__

AUTOSTART = os.path.expanduser("~/.config/autostart/kunji.desktop")
DESKTOP = os.path.expanduser("~/.local/share/applications/kunji.desktop")


def _nofocus(w):
    w.set_can_focus(False)
    if isinstance(w, Gtk.Button):
        w.set_focus_on_click(False)
    return w


class OptionsPanel(Gtk.Box):
    def __init__(self, kb):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.kb = kb
        self.get_style_context().add_class("options")
        self.set_margin_start(16); self.set_margin_end(16); self.set_margin_bottom(10); self.set_margin_top(4)
        cols = Gtk.Box(spacing=28, homogeneous=True)
        self.pack_start(cols, True, True, 0)
        self.widgets = {}

        def column(title):
            c = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            lab = Gtk.Label(xalign=0)
            lab.set_markup("<b>%s</b>" % title)
            c.pack_start(lab, False, False, 2)
            cols.pack_start(c, True, True, 0)
            return c

        def check(col, key, text, on, cb):
            b = _nofocus(Gtk.CheckButton(label=text, active=on))
            b.connect("toggled", cb)
            col.pack_start(b, False, False, 0)
            self.widgets[key] = b
            return b

        def note(col, markup):
            lab = Gtk.Label(xalign=0, wrap=True, max_width_chars=40)
            lab.set_markup("<small>%s</small>" % markup)
            col.pack_start(lab, False, False, 0)

        cfg = kb.cfg
        c1 = column("Typing")
        check(c1, "sound", "Click sound when I press a key", cfg["click_sound"],
              lambda b: self._set("click_sound", b.get_active()))
        self.widgets["click"] = click = _nofocus(Gtk.RadioButton.new_with_label(None, "Click on keys"))
        self.widgets["hover"] = hover = _nofocus(
            Gtk.RadioButton.new_with_label_from_widget(click, "Hover over keys"))
        (hover if cfg["hover_typing"] else click).set_active(True)
        hover.connect("toggled", lambda b: self._set("hover_typing", b.get_active()))
        c1.pack_start(click, False, False, 0)
        c1.pack_start(hover, False, False, 0)
        self.delay_label = Gtk.Label(xalign=0)
        c1.pack_start(self.delay_label, False, False, 0)
        self.widgets["delay"] = delay = _nofocus(Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.3, 3.0, 0.1))
        delay.set_draw_value(False)
        delay.set_value(cfg["hover_delay_ms"] / 1000)
        delay.connect("value-changed", self._delay)
        c1.pack_start(delay, False, False, 0)
        self._delay(delay, save=False)

        c2 = column("Look")
        check(c2, "numpad", "Number pad", cfg["numpad"], lambda b: self._numpad(b.get_active()))
        check(c2, "light", "Light colours", cfg["theme"] == "light",
              lambda b: self._set("theme", "light" if b.get_active() else "dark"))
        c2.pack_start(Gtk.Label(label="How see-through “Fade” is:", xalign=0), False, False, 0)
        self.widgets["fade"] = fade = _nofocus(Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.2, 0.9, 0.05))
        fade.set_draw_value(False)
        fade.set_inverted(True)
        fade.set_value(cfg["fade_opacity"])
        fade.connect("value-changed", lambda s: self._set("fade_opacity", round(s.get_value(), 2)))
        c2.pack_start(fade, False, False, 0)

        c3 = column("Starting Kunji")
        check(c3, "autostart", "Open the keyboard when I log in", os.path.exists(AUTOSTART), self._autostart)
        note(c3, "Click the <b>Kunji</b> icon in the dock or app list to show / hide it, "
                 "or press <b>Ctrl + Super + O</b> (like Ctrl + Win + O on Windows).")
        how = getattr(kb.sender, "name", None)
        text = {"uinput": "Types through a virtual keyboard device.",
                "mutter": "Types through GNOME's remote-desktop service, so GNOME shows its orange "
                          "sharing icon while you type. <tt>./install.sh --uinput</tt> removes that.",
                "xdotool": "Types through xdotool (X11)."}.get(how, "<b>No typing method found!</b>")
        note(c3, "%s  Kunji %s" % (text, __version__))

        done = _nofocus(Gtk.Button(label="Done"))
        done.get_style_context().add_class("tool")
        done.set_size_request(120, 34)
        done.connect("clicked", lambda *_: kb.close_options())
        self.widgets["done"] = done
        bb = Gtk.Box()
        bb.pack_end(done, False, False, 0)
        self.pack_end(bb, False, False, 0)

    def _set(self, k, v):
        self.kb.cfg[k] = v
        self.kb.apply_options()

    def _delay(self, s, save=True):
        v = round(s.get_value(), 1)
        self.delay_label.set_text("Hover time: %.1f seconds" % v)
        if save:
            self._set("hover_delay_ms", int(v * 1000))

    def _numpad(self, on):
        if on != self.kb.cfg["numpad"]:
            self.kb.toggle_numpad()

    def _autostart(self, b):
        if b.get_active():
            os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
            exe = os.path.expanduser("~/.local/bin/kunji")
            with open(AUTOSTART, "w") as f:
                f.write("[Desktop Entry]\nType=Application\nName=Kunji On-Screen Keyboard\n"
                        "Exec=%s --show\nIcon=kunji\nX-GNOME-Autostart-enabled=true\n" % exe)
        elif os.path.exists(AUTOSTART):
            os.remove(AUTOSTART)
