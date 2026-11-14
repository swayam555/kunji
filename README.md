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
- **Screenshots never show the keyboard**: when you take one, Kunji hides itself, GNOME's
  screenshot tool opens, and the keyboard comes back as soon as you've taken the shot (or pressed Esc).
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

### Screenshots without the keyboard
GNOME has no way to leave one window out of a screenshot, so Kunji steps aside instead:
it hides, waits a moment for the screen to redraw, opens GNOME's normal screenshot tool,
and shows itself again when the tool closes. The picture is saved and copied exactly as usual.

- `install.sh` moves **your own screenshot shortcuts** to Kunji, keeping the same keys
  (on this computer: Ctrl+Shift+S = screenshot tool, Shift+PrtScn = whole screen).
  Your old keys are saved in `~/.config/kunji/gnome-screenshot-keys.json`; `./uninstall.sh` puts them back.
  Don't want this? `./install.sh --no-screenshot-keys`.
- Kunji's own **PrtScn** key does the same (Shift+PrtScn = whole screen at once).
- From a terminal: `kunji --screenshot` (screenshot tool) or `kunji --screenshot=screen`.
- Works whether or not the keyboard is open.
- Not covered: the screenshot button in GNOME's top-right menu (GNOME gives apps no way to know
  about it). Use the keys above.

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
python3 -m unittest tests.test_keys tests.test_hotkeys   # layout, sticky keys, screenshot-key takeover
tests/run_isolated.sh                    # 43 end-to-end checks in an invisible GNOME session
tests/run_isolated.sh --cmd python3 tests/test_screenshot.py   # 14 screenshot checks
```
The end-to-end run starts a hidden GNOME Shell, opens a real text window, clicks Kunji's keys
with a virtual mouse and checks the text that arrives and that focus never moved.
Nothing shows on your screen. The screenshot test compares real screenshots pixel by pixel:
a normal one shows the keyboard, the ones Kunji takes must not.
