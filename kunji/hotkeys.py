"""Points GNOME's screenshot shortcuts at Kunji, so the keyboard is never in a screenshot.

    python3 -m kunji.hotkeys install BIN   take over the screenshot keys (used by install.sh)
    python3 -m kunji.hotkeys restore       give them back to GNOME (used by uninstall.sh)
    python3 -m kunji.hotkeys status

GNOME Shell's own shortcuts (by default Print = screenshot tool, Shift+Print = whole
screen) are moved to custom shortcuts with the SAME keys that run `kunji --screenshot`.
Kunji hides itself, opens the same GNOME screenshot tool, and comes back afterwards.
The original keys are saved in ~/.config/kunji/gnome-screenshot-keys.json and put back by restore.
"""
import json
import os
import sys

from gi.repository import Gio

from . import config

SHELL_KEYS = "org.gnome.shell.keybindings"
MEDIA = "org.gnome.settings-daemon.plugins.media-keys"
CUSTOM = MEDIA + ".custom-keybinding"
BASE = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"
# GNOME setting -> what Kunji runs instead
TAKEOVER = {"show-screenshot-ui": ("Screenshot (Kunji hides itself)", "--screenshot"),
            "screenshot": ("Screenshot of the whole screen (Kunji hides itself)", "--screenshot=screen")}


def backup_path():
    return os.path.join(os.path.dirname(config.path()), "gnome-screenshot-keys.json")


def _have(schema):
    src = Gio.SettingsSchemaSource.get_default()
    return src is not None and src.lookup(schema, True) is not None


def _custom_paths(media):
    return list(media.get_strv("custom-keybindings"))


def _remove_ours(media):
    paths = _custom_paths(media)
    keep = [p for p in paths if not p.startswith(BASE + "kunji-shot")]
    for p in paths:
        if p not in keep:
            Gio.Settings.new_with_path(CUSTOM, p).reset("binding")
            for k in ("name", "command"):
                Gio.Settings.new_with_path(CUSTOM, p).reset(k)
    media.set_strv("custom-keybindings", keep)


def install(binary):
    if not (_have(SHELL_KEYS) and _have(MEDIA)):
        print("   not GNOME: screenshot keys left alone (use `kunji --screenshot` or Kunji's PrtScn key)")
        return
    shell, media = Gio.Settings.new(SHELL_KEYS), Gio.Settings.new(MEDIA)
    bp = backup_path()
    if os.path.exists(bp):   # installed before: GNOME's keys are already moved, keep the first backup
        with open(bp) as f:
            saved = json.load(f)
    else:
        saved = {k: list(shell.get_strv(k)) for k in TAKEOVER}
        os.makedirs(os.path.dirname(bp), exist_ok=True)
        with open(bp, "w") as f:
            json.dump(saved, f, indent=2)
    _remove_ours(media)
    paths = _custom_paths(media)
    n = 0
    for key, (name, arg) in TAKEOVER.items():
        for accel in saved.get(key, []):
            p = "%skunji-shot%d/" % (BASE, n)
            n += 1
            s = Gio.Settings.new_with_path(CUSTOM, p)
            s.set_string("name", name)
            s.set_string("command", "%s %s" % (binary, arg))
            s.set_string("binding", accel)
            paths.append(p)
            print("   %-22s -> kunji %s" % (accel, arg))
        shell.set_strv(key, [])
    media.set_strv("custom-keybindings", paths)
    Gio.Settings.sync()


def restore():
    if not (_have(SHELL_KEYS) and _have(MEDIA)):
        return
    shell, media = Gio.Settings.new(SHELL_KEYS), Gio.Settings.new(MEDIA)
    _remove_ours(media)
    bp = backup_path()
    if os.path.exists(bp):
        with open(bp) as f:
            saved = json.load(f)
        for key, accels in saved.items():
            if key in TAKEOVER:
                shell.set_strv(key, accels)
        os.remove(bp)
    else:
        for key in TAKEOVER:
            if not shell.get_strv(key):
                shell.reset(key)
    Gio.Settings.sync()
    print("   GNOME's screenshot keys are back")


def status():
    shell, media = Gio.Settings.new(SHELL_KEYS), Gio.Settings.new(MEDIA)
    for key in TAKEOVER:
        print("GNOME %-20s %s" % (key, shell.get_strv(key)))
    for p in _custom_paths(media):
        if p.startswith(BASE + "kunji-shot"):
            s = Gio.Settings.new_with_path(CUSTOM, p)
            print("Kunji %-20s %s" % (s.get_string("binding"), s.get_string("command")))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "install":
        install(sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser("~/.local/bin/kunji"))
    elif cmd == "restore":
        restore()
    else:
        status()
