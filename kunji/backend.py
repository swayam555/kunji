"""Sends key presses to whichever window has keyboard focus.

Three ways, best first:
  uinput  - a virtual keyboard device in the kernel (/dev/uinput). Looks exactly
            like a real USB keyboard to every app. Needs write access to
            /dev/uinput (install.sh --uinput adds a udev rule for that, once).
  mutter  - GNOME's remote-desktop D-Bus API. Works on GNOME Wayland with no
            setup and no root. GNOME shows its "screen sharing" icon in the top
            bar while it is in use, so the session is closed after a few idle seconds.
  xdotool - plain X11 sessions.
"""
import fcntl
import os
import shutil
import struct
import subprocess
import time

EV_SYN, EV_KEY, SYN_REPORT = 0, 1, 0
UI_SET_EVBIT, UI_SET_KEYBIT = 0x40045564, 0x40045565
UI_DEV_SETUP, UI_DEV_CREATE, UI_DEV_DESTROY = 0x405C5503, 0x5501, 0x5502


class UInput:
    name = "uinput"

    def __init__(self, path="/dev/uinput"):
        self.fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_KEY)
        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_SYN)
        for code in range(1, 256):
            fcntl.ioctl(self.fd, UI_SET_KEYBIT, code)
        # struct uinput_setup { struct input_id {u16 bustype, vendor, product, version}; char name[80]; u32 ff }
        setup = struct.pack("HHHH80sI", 0x03, 0x4B4A, 0x0001, 1, b"Kunji on-screen keyboard", 0)
        fcntl.ioctl(self.fd, UI_DEV_SETUP, setup)
        fcntl.ioctl(self.fd, UI_DEV_CREATE)
        time.sleep(0.2)  # give the compositor a moment to pick up the new keyboard

    @staticmethod
    def available(path="/dev/uinput"):
        return os.access(path, os.W_OK)

    def key(self, code, down):
        t = time.time()
        sec, usec = int(t), int((t % 1) * 1e6)
        os.write(self.fd, struct.pack("llHHi", sec, usec, EV_KEY, code, 1 if down else 0)
                 + struct.pack("llHHi", sec, usec, EV_SYN, SYN_REPORT, 0))

    def idle(self):
        pass

    def close(self):
        try:
            fcntl.ioctl(self.fd, UI_DEV_DESTROY)
            os.close(self.fd)
        except OSError:
            pass


class Mutter:
    name = "mutter"
    BUS = "org.gnome.Mutter.RemoteDesktop"
    PATH = "/org/gnome/Mutter/RemoteDesktop"
    SESSION = "org.gnome.Mutter.RemoteDesktop.Session"

    def __init__(self):
        from gi.repository import Gio
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.session = None

    @classmethod
    def available(cls):
        try:
            from gi.repository import Gio, GLib
            bus = Gio.bus_get_sync(Gio.BusType.SESSION)
            r = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                              "NameHasOwner", GLib.Variant("(s)", (cls.BUS,)), None, 0, 1000, None)
            return r.unpack()[0]
        except Exception:
            return False

    def _call(self, path, iface, method, args=None):
        return self.bus.call_sync(self.BUS, path, iface, method, args, None, 0, 3000, None)

    def _open(self):
        sp = self._call(self.PATH, self.BUS, "CreateSession").unpack()[0]
        self._call(sp, self.SESSION, "Start")
        time.sleep(0.06)  # GNOME adds the virtual keyboard asynchronously; the first key could be lost
        self.session = sp

    def key(self, code, down):
        from gi.repository import GLib
        args = GLib.Variant("(ub)", (code, down))
        for attempt in (0, 1):
            try:
                if not self.session:
                    self._open()
                self._call(self.session, self.SESSION, "NotifyKeyboardKeycode", args)
                return
            except Exception:
                self.session = None  # GNOME closed it; open a fresh one and retry once
                if attempt:
                    raise

    def idle(self):
        """Nothing is held down any more: close the session so GNOME's icon goes away."""
        if self.session:
            try:
                self._call(self.session, self.SESSION, "Stop")
            except Exception:
                pass
            self.session = None

    def close(self):
        self.idle()


class XDoTool:
    name = "xdotool"

    def key(self, code, down):
        subprocess.run(["xdotool", "keydown" if down else "keyup", str(code + 8)], timeout=2)

    def idle(self):
        pass

    def close(self):
        pass


class Recorder:
    """For tests: remembers what would have been sent."""
    name = "test"

    def __init__(self):
        self.events = []

    def key(self, code, down):
        self.events.append((code, down))

    def idle(self):
        self.events.append("idle")

    def close(self):
        pass


def pick(prefer=None):
    """prefer: None/'auto', 'uinput', 'mutter' or 'xdotool'."""
    prefer = prefer or os.environ.get("KUNJI_BACKEND") or "auto"
    if prefer in ("auto", "uinput") and UInput.available():
        try:
            return UInput()
        except OSError:
            pass
    if prefer in ("auto", "mutter") and Mutter.available():
        return Mutter()
    if prefer in ("auto", "xdotool") and shutil.which("xdotool") and os.environ.get("XDG_SESSION_TYPE") == "x11":
        return XDoTool()
    if prefer == "test":
        return Recorder()
    return None
