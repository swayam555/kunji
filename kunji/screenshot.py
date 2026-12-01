"""Screenshots that leave the keyboard out.

GNOME can't be told "don't capture this window", so Kunji hides itself, waits for the
screen to redraw without it, opens GNOME's own screenshot tool, and comes back when
you have taken the shot (or pressed Esc).

GNOME Shell only takes screenshot requests from a few well-known D-Bus names. The
GNOME Screenshot app uses org.gnome.Screenshot for this, so Kunji borrows that name
for the moment it needs it (no extra permission, no dialog).
"""
import os
import subprocess
import sys
import time

from gi.repository import Gio, GLib

SHELL = ("org.gnome.Shell.Screenshot", "/org/gnome/Shell/Screenshot", "org.gnome.Shell.Screenshot")
NAME = "org.gnome.Screenshot"
MODES = ("area", "screen")   # area = GNOME's screenshot tool (pick area/screen/window); screen = whole screen now
HIDE_DELAY_MS = 250          # time for the compositor to draw a frame without the keyboard


def _own_name(bus):
    reply = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                          "RequestName", GLib.Variant("(su)", (NAME, 4)),  # 4 = DO_NOT_QUEUE
                          GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 3000, None)
    return reply.unpack()[0] in (1, 4)  # primary owner / already the owner


def _release_name(bus):
    try:
        bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                      "ReleaseName", GLib.Variant("(s)", (NAME,)), None, Gio.DBusCallFlags.NONE, 3000, None)
    except GLib.Error:
        pass


def screenshot_path():
    pics = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or os.path.expanduser("~/Pictures")
    d = os.path.join(pics, "Screenshots")
    os.makedirs(d, exist_ok=True)
    base = time.strftime("Screenshot from %Y-%m-%d %H-%M-%S")
    p, n = os.path.join(d, base + ".png"), 1
    while os.path.exists(p):
        n += 1
        p = os.path.join(d, "%s-%d.png" % (base, n))
    return p


def _bolo(on):
    """Best effort: ask Bolo (the voice-typing app) to hide its floating button and windows for the
    shot, and to show them again. Does nothing if Bolo isn't installed or running."""
    exe = os.path.expanduser("~/.local/bin/bolo")
    if not os.path.exists(exe):
        return
    try:
        subprocess.run([exe, "stealth", "on" if on else "off"], timeout=3, capture_output=True)
        if on:
            time.sleep(0.3)         # let the compositor draw a frame without Bolo
    except (OSError, subprocess.SubprocessError):
        pass


def take(mode, done):
    """Asks GNOME Shell for a screenshot. Calls done(ok, path_or_uri, error) on the main loop."""
    _bolo(True)
    _real_done = done

    def done(ok, where, err):          # noqa: F811  (Bolo comes back whatever happens)
        _bolo(False)
        _real_done(ok, where, err)

    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        if not _own_name(bus):
            done(False, "", "another screenshot program is busy (org.gnome.Screenshot is taken)")
            return
    except GLib.Error as e:
        done(False, "", e.message)
        return

    def finish(b, res):
        try:
            ok, where = b.call_finish(res).unpack()
            err = "" if ok else "cancelled"
        except GLib.Error as e:
            ok, where, err = False, "", e.message
        _release_name(bus)
        done(ok, where, err)

    if mode == "screen":
        bus.call(*SHELL, "Screenshot", GLib.Variant("(bbs)", (False, True, screenshot_path())),
                 GLib.VariantType("(bs)"), Gio.DBusCallFlags.NONE, 20000, None, finish)
    else:
        # GNOME's screenshot tool stays open until you capture or press Esc: no timeout.
        bus.call(*SHELL, "InteractiveScreenshot", None, GLib.VariantType("(bs)"),
                 Gio.DBusCallFlags.NONE, GLib.MAXINT32, None, finish)


def log(msg):
    print("kunji: " + msg, file=sys.stderr, flush=True)
