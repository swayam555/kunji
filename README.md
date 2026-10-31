# Kunji: a Windows-style on-screen keyboard for Linux

Click keys with the mouse (or a touchscreen) and they get typed into whatever app you
were using, just like the Windows On-Screen Keyboard (`osk.exe`).

- Full keyboard: Esc, number row, Tab, Caps, Shift, Ctrl, ⊞ Super, Alt, AltGr, arrows,
  Home/End/PgUp/PgDn/Ins/Del, PrtScn, ScrLk, Pause, Menu key, and an optional **number pad**.
- **Fn** turns the number row into **F1–F12**.
- **Sticky keys like Windows**: click Shift/Ctrl/Alt once = only for the next key; click again = locked;
  a third click = off. So `Ctrl` then `C` = copy. Click ⊞ twice for a plain Super press (Activities).
- **Hold** a key (keep the mouse button down) and it repeats, like a real key.
- The keyboard **never takes focus** from the app you're typing in.
- **Dock** (stick to the bottom of the screen), **Fade** (see-through), **Hide**, drag the title bar
  to move it, drag the ◢ corner to resize it.
- **Options**: click sound, **hover typing** (rest the pointer on a key to type it), hover time,
  light/dark colours, how see-through Fade is, open at login.

## Install

```bash
./install.sh            # app menu + dock icon + Ctrl+Super+O shortcut (no sudo)
./install.sh --uinput   # optional, asks for your password once (see below)
```

Then click the **Kunji** icon in the dock or app list. Click it again (or press
**Ctrl + Super + O**, same as Ctrl + Win + O on Windows) to hide or show it.
`kunji --show`, `kunji --hide`, `kunji --quit` work from a terminal too.

### Why `--uinput`?
On GNOME Wayland, apps aren't allowed to fake key presses. Out of the box Kunji uses GNOME's
remote-desktop service, which works with no setup, but GNOME shows its orange "sharing"
icon in the top bar while you type (it goes away a few seconds after you stop).
`./install.sh --uinput` adds one udev rule so Kunji can create a virtual keyboard device instead,
which works like a real USB keyboard and has no icon.

Uninstall: `./uninstall.sh` (add `--purge` to delete your settings too).

## GNOME's built-in screen keyboard
GNOME has its own: **Settings → Accessibility → Typing → Screen Keyboard**. It pops up by itself
when you tap a text box on a touchscreen, but it has no Ctrl/Alt/F-keys/arrows and is made for
touch. Kunji is the Windows-style, full keyboard you can use with a mouse.

## Limits
- Labels are for the US layout (the layout this computer uses).
- GNOME's Activities overview and the lock screen hide all app windows, so Kunji can't be used there.

## Tests
```bash
python3 -m unittest tests.test_keys      # layout + sticky-key logic
tests/run_isolated.sh                    # 43 end-to-end checks in an invisible GNOME session
```
The end-to-end run starts a hidden GNOME Shell, opens a real text window, clicks Kunji's keys
with a virtual mouse and checks the text that arrives and that focus never moved.
Nothing shows on your screen.
