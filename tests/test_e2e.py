"""End-to-end test. Runs ONLY inside tests/run_isolated.sh (an invisible GNOME session).

A real Wayland text window has keyboard focus. A virtual mouse (GNOME's
remote-desktop API) clicks keys on the Kunji window, and we check that the
text window got the right text and never lost focus.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

from gi.repository import Gio, GLib

assert os.environ.get("WAYLAND_DISPLAY") == "wl-kunji-test", "run me with tests/run_isolated.sh"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TMP = tempfile.mkdtemp(prefix="kunji-t-", dir=os.environ["XDG_RUNTIME_DIR"])
SHOTS = os.environ.get("KUNJI_SHOTS")
results = []


class Pointer:
    RD = "org.gnome.Mutter.RemoteDesktop"

    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.sp = self.bus.call_sync(self.RD, "/org/gnome/Mutter/RemoteDesktop", self.RD, "CreateSession",
                                     None, None, 0, 5000, None).unpack()[0]
        self._c("Start")
        self.x = self.y = None

    def _c(self, m, args=None):
        self.bus.call_sync(self.RD, self.sp, self.RD + ".Session", m, args, None, 0, 5000, None)

    def move(self, x, y):
        # go to the top-left corner first every time, so the position can never drift
        self._c("NotifyPointerMotionRelative", GLib.Variant("(dd)", (-5000.0, -5000.0)))
        self._c("NotifyPointerMotionRelative", GLib.Variant("(dd)", (float(x), float(y))))
        self.x, self.y = x, y
        time.sleep(0.05)

    def nudge(self, dx, dy):
        """small relative move (no trip to the corner), for dragging"""
        self._c("NotifyPointerMotionRelative", GLib.Variant("(dd)", (float(dx), float(dy))))
        time.sleep(0.04)

    def button(self, down):
        self._c("NotifyPointerButton", GLib.Variant("(ib)", (272, down)))

    def key(self, keysym):
        for d in (True, False):
            self._c("NotifyKeyboardKeysym", GLib.Variant("(ub)", (keysym, d)))


def read(p):
    for _ in range(50):
        try:
            with open(p) as f:
                return json.load(f)
        except (OSError, ValueError):
            time.sleep(0.1)
    raise RuntimeError("no state in " + p)


def wait(cond, timeout=8.0, what=""):
    end = time.time() + timeout
    while time.time() < end:
        v = cond()
        if v:
            return v
        time.sleep(0.1)
    raise AssertionError("timed out: " + what)


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "   " + str(detail)), flush=True)


def shot(name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        subprocess.run([sys.executable, os.path.join(HERE, "gnome_screenshot.py"),
                        os.path.join(SHOTS, name + ".png")], capture_output=True, timeout=15)


def main():
    ptr = Pointer()
    time.sleep(1)
    ptr.key(0xff1b)  # leave the Activities overview the headless session starts in
    time.sleep(1)
    target_state = os.path.join(TMP, "target.json")
    env = dict(os.environ, GDK_BACKEND="wayland")
    target = subprocess.Popen([sys.executable, os.path.join(HERE, "e2e_target.py"), target_state], env=env)
    wait(lambda: read(target_state)["focused"], 15, "target focused")
    tgt = lambda: read(target_state)  # noqa: E731

    dump = os.path.join(TMP, "kb.json")
    kenv = dict(os.environ, KUNJI_TEST_DUMP=dump, KUNJI_BACKEND="mutter", KUNJI_DEBUG="1")
    kb_log = open(os.path.join(TMP, "kunji.log"), "w")
    kunji = [os.path.join(ROOT, "bin", "kunji")]
    proc = subprocess.Popen(kunji, env=kenv, stdout=kb_log, stderr=kb_log)
    st = wait(lambda: os.path.exists(dump) and read(dump).get("keys") and read(dump), 40, "keyboard shown")
    time.sleep(1.5)
    st = read(dump)
    check("keyboard opens and uses GNOME typing", st["visible"] and st["backend"] == "mutter", st.get("backend"))
    check("text window kept focus when keyboard opened", tgt()["focused"] and tgt()["focus_lost"] == 0, tgt())
    shot("01-open")

    def center(r):
        return r[0] + r[2] // 2, r[1] + r[3] // 2

    def click(kid, hold=0.06, tool=False):
        s = read(dump)
        r = (s["tools"] if tool else s["keys"])[kid]
        ptr.move(*center(r))
        ptr.button(True)
        time.sleep(hold)
        ptr.button(False)
        time.sleep(0.12)

    def typed():
        return tgt()["text"]

    def clear():
        target.send_signal(10)
        time.sleep(0.3)

    from kunji import keys as K
    L = K.LETTERS

    def letters(word):
        for ch in word:
            click(str(L[ch]))

    ptr.move(*center(read(dump)["keys"][str(L["h"])]))
    time.sleep(1.0)  # rest on the key first
    letters("hello")
    click(str(K.SPACE))
    letters("world")
    time.sleep(0.4)
    check("click letters types 'hello world'", typed() == "hello world", repr(typed()))
    check("text window never lost focus while clicking keys", tgt()["focus_lost"] == 0, tgt())

    clear()
    for ch in "tap":  # jump in from outside the keyboard and click at once, like a touchscreen tap
        ptr.move(300, 150)
        time.sleep(0.3)
        click(str(L[ch]), hold=0.03)
    time.sleep(0.3)
    check("quick taps right after the pointer jumps in still type", typed() == "tap", repr(typed()))

    clear()
    click("shift")
    check("Shift lights up (latched)", read(dump)["mods"]["shift"] == 1)
    check("letter labels turn upper-case with Shift", "label:H" in read(dump)["keys"])
    letters("hi")
    time.sleep(0.3)
    check("Shift is one-shot: 'Hi'", typed() == "Hi", repr(typed()))
    check("Shift goes off after one key", read(dump)["mods"]["shift"] == 0)

    clear()
    click("shift"); click("3")       # @
    click("shift"); click("53")      # ?
    click("12")                      # -
    time.sleep(0.3)
    check("Shift + number row gives symbols '@?-'", typed() == "@?-", repr(typed()))

    clear()
    click(str(K.CAPSLOCK))
    letters("ab")
    click(str(K.CAPSLOCK))
    letters("c")
    time.sleep(0.3)
    check("Caps Lock: 'ABc'", typed() == "ABc", repr(typed()))

    clear()
    letters("abc")
    click("shift"); click("shift")   # lock
    check("double-click Shift locks it", read(dump)["mods"]["shift"] == 2)
    letters("de")
    click("shift")
    letters("f")
    time.sleep(0.3)
    check("locked Shift stays for many keys: 'abcDEf'", typed() == "abcDEf", repr(typed()))

    click("ctrl"); click(str(L["a"]))   # select all
    click(str(K.BACKSPACE))
    time.sleep(0.3)
    check("Ctrl+A then Backspace clears the text", typed() == "", repr(typed()))

    clear()
    letters("ab")
    click(str(K.ENTER))
    letters("c")
    click(str(K.LEFT)); click(str(K.LEFT))
    letters("x")
    time.sleep(0.3)
    check("Enter and arrow keys work", typed() == "abx\nc", repr(typed()))

    clear()
    click(str(L["z"]), hold=1.5)
    time.sleep(0.3)
    n = typed().count("z")
    check("holding a key repeats it (like a real key)", n >= 5 and set(typed()) == {"z"}, repr(typed()))

    clear()
    click("fn")
    check("Fn turns the number row into F1–F12", "label:F1" in read(dump)["keys"])
    click("fn"); click("fn")
    check("Fn back off", "label:F1" not in read(dump)["keys"])

    # number pad
    click("numpad", tool=True)
    time.sleep(1.0)
    check("NumPad button shows the number pad", "kp7" in read(dump)["keys"])
    w = read(dump)["window"]
    check("keyboard with number pad still fits on screen", w[0] >= 0 and w[0] + w[2] <= 1280, w)
    clear()
    click("kp7"); click(str(K.KP["+"])); click("kp1")
    time.sleep(0.3)
    check("number pad types '7+1'", typed() == "7+1", repr(typed()))
    shot("02-numpad")
    click("numpad", tool=True)
    time.sleep(1.0)
    check("NumPad button hides it again", "kp7" not in read(dump)["keys"])

    # window tools
    click("fade", tool=True)
    time.sleep(0.4)
    check("Fade makes it see-through", abs(read(dump)["opacity"] - 0.55) < 0.05, read(dump)["opacity"])
    click("fade", tool=True)
    time.sleep(0.4)
    check("Fade again makes it solid", read(dump)["opacity"] > 0.99)

    before = read(dump)["window"]
    t = read(dump)["titlebar"]
    ptr.move(t[0] + 120, t[1] + t[3] // 2)
    ptr.button(True)
    time.sleep(0.2)
    for i in range(1, 11):
        ptr.nudge(15, -20)
    time.sleep(0.2)
    ptr.button(False)
    time.sleep(0.8)
    after = read(dump)["window"]
    check("drag the title bar to move the keyboard", after[0] > before[0] + 120 and after[1] < before[1] - 160,
          (before, after))
    check("still no focus stolen after dragging", tgt()["focus_lost"] == 0, tgt())

    click("dock", tool=True)
    time.sleep(1.0)
    w = read(dump)["window"]
    check("Dock sticks it to the bottom, full width (next to the dock)", w[0] + w[2] == 1280 and w[2] >= 1150 and w[1] + w[3] == 800, w)
    shot("03-docked")
    click("dock", tool=True)
    time.sleep(1.0)
    w2 = read(dump)["window"]
    check("Dock again puts it back", w2[2] < 1280, w2)

    # app icon / shortcut behaviour: running `kunji` again toggles it
    subprocess.run(kunji, env=kenv, timeout=20)
    time.sleep(0.8)
    check("running kunji again hides it", read(dump)["visible"] is False)
    subprocess.run(kunji, env=kenv, timeout=20)
    time.sleep(1.0)
    check("and again shows it", read(dump)["visible"] is True)
    check("showing it did not steal focus", tgt()["focused"] and tgt()["focus_lost"] == 0, tgt())
    clear()
    letters("ok")
    time.sleep(0.3)
    check("typing works after hide/show", typed() == "ok", repr(typed()))

    click("hide", tool=True)
    time.sleep(0.6)
    check("Hide button hides it", read(dump)["visible"] is False)
    subprocess.run(kunji + ["--show"], env=kenv, timeout=20)
    time.sleep(1.0)

    # hover typing
    subprocess.run(kunji + ["--quit"], env=kenv, timeout=20)
    proc.wait(10)
    cfgp = os.path.join(os.environ["XDG_CONFIG_HOME"], "kunji", "config.json")
    cfg = json.load(open(cfgp))
    check("settings are saved", "geometry" in cfg and cfg["numpad"] is False)
    cfg.update(hover_typing=True, hover_delay_ms=600)
    json.dump(cfg, open(cfgp, "w"))
    os.remove(dump)
    proc = subprocess.Popen(kunji, env=kenv, stdout=kb_log, stderr=kb_log)
    wait(lambda: os.path.exists(dump) and read(dump).get("keys"), 40, "keyboard back")
    time.sleep(1.5)
    clear()
    s = read(dump)
    ptr.move(*center(s["keys"][str(L["q"])]))
    time.sleep(1.0)
    ptr.move(*center(s["keys"][str(L["w"])]))
    time.sleep(0.3)  # too short: must not type
    ptr.move(*center(s["keys"][str(L["e"])]))
    time.sleep(1.0)
    check("hover typing: rest on q and e types 'qe' (passing over w doesn't)", typed() == "qe", repr(typed()))

    click("options", tool=True)
    time.sleep(1.0)
    check("Options page opens inside the keyboard", read(dump)["options_open"] and "sound" in read(dump).get("options", {}))
    shot("04-options")

    def click_opt(name):
        ptr.move(*center(read(dump)["options"][name]))
        ptr.button(True); time.sleep(0.05); ptr.button(False)
        time.sleep(0.4)
    click_opt("sound")
    check("clicking 'Click sound' turns it on", read(dump)["cfg"]["click_sound"] is True)
    click_opt("click")
    check("clicking 'Click on keys' turns hover typing off", read(dump)["cfg"]["hover_typing"] is False)
    click_opt("numpad")
    check("Number pad checkbox works from Options", read(dump)["cfg"]["numpad"] is True and read(dump)["options_open"])
    click_opt("done")
    time.sleep(0.5)
    check("Done goes back to the keys", not read(dump)["options_open"] and "kp7" in read(dump)["keys"])
    check("using Options never stole focus", tgt()["focused"] and tgt()["focus_lost"] == 0, tgt())
    clear()
    letters("yes")
    time.sleep(0.3)
    check("typing works after Options", typed() == "yes", repr(typed()))

    subprocess.run(kunji + ["--quit"], env=kenv, timeout=20)
    try:
        proc.wait(10)
        check("--quit closes it", True)
    except subprocess.TimeoutExpired:
        proc.kill()
        check("--quit closes it", False)
    target.terminate()
    kb_log.close()
    log = open(os.path.join(TMP, "kunji.log")).read()
    if SHOTS:
        open(os.path.join(SHOTS, "kunji.log"), "w").write(log)
    print(log[-2000:])
    bad = [n for n, ok in results if not ok]
    print("\n%d passed, %d failed" % (len(results) - len(bad), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.path.insert(0, ROOT)
    sys.exit(main())
