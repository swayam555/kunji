"""End-to-end test of screenshots without the keyboard in them.
Runs ONLY inside the invisible GNOME session:   tests/run_isolated.sh --cmd python3 tests/test_screenshot.py

A baseline screenshot (taken by the test itself) shows the keyboard. Then Kunji takes
screenshots three ways (kunji --screenshot=screen, GNOME's screenshot tool through
kunji --screenshot, and Kunji's own PrtScn key) and the pixels where the keyboard sits
must look like the desktop, not like the keyboard. The keyboard must come back after each.
"""
import glob
import os
import subprocess
import sys
import time
from urllib.parse import unquote, urlparse

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import test_e2e as E  # noqa: E402  (asserts we are in the invisible session)

PICS = os.path.join(os.environ["XDG_RUNTIME_DIR"], "pictures")
KEY_GREY = (0x2e, 0x2e, 0x31)   # the colour of a key in the dark theme
ESC, RETURN = 0xff1b, 0xff0d


def keyboard_pixels(png, rect):
    """How many sampled pixels inside rect have the key colour (0..1)."""
    pb = GdkPixbuf.Pixbuf.new_from_file(png)
    px, stride, nch = pb.get_pixels(), pb.get_rowstride(), pb.get_n_channels()
    x0, y0, w, h = rect
    hits = total = 0
    for y in range(y0 + 4, min(y0 + h, pb.get_height()) - 4, 6):
        for x in range(x0 + 4, min(x0 + w, pb.get_width()) - 4, 6):
            i = y * stride + x * nch
            r, g, b = px[i], px[i + 1], px[i + 2]
            total += 1
            if abs(r - KEY_GREY[0]) < 6 and abs(g - KEY_GREY[1]) < 6 and abs(b - KEY_GREY[2]) < 6:
                hits += 1
    return hits / max(1, total)


def main():
    ptr = E.Pointer()
    time.sleep(1)
    ptr.key(ESC)  # leave the Activities overview the headless session starts in
    time.sleep(1)
    dump = os.path.join(E.TMP, "kb.json")
    kenv = dict(os.environ, KUNJI_TEST_DUMP=dump, KUNJI_BACKEND="mutter")
    log = open(os.path.join(E.TMP, "kunji.log"), "w")
    kunji = [os.path.join(ROOT, "bin", "kunji")]
    proc = subprocess.Popen(kunji, env=kenv, stdout=log, stderr=log)
    E.wait(lambda: os.path.exists(dump) and E.read(dump).get("keys"), 40, "keyboard shown")
    time.sleep(1.5)
    st = E.read(dump)
    win = st["window"]
    check, read, wait = E.check, E.read, E.wait

    base = os.path.join(E.TMP, "baseline.png")
    subprocess.run([sys.executable, os.path.join(HERE, "gnome_screenshot.py"), base], check=True, timeout=15)
    seen = keyboard_pixels(base, win)
    check("baseline: a normal screenshot shows the keyboard", seen > 0.3, seen)

    def new_shots(before):
        return sorted(set(glob.glob(os.path.join(PICS, "**", "*.png"), recursive=True)) - before)

    def all_shots():
        return set(glob.glob(os.path.join(PICS, "**", "*.png"), recursive=True))

    # 1. whole screen at once
    before = all_shots()
    subprocess.run(kunji + ["--screenshot=screen"], env=kenv, timeout=20)
    s = wait(lambda: (read(dump).get("shot") or {}).get("mode") == "screen" and read(dump), 15, "screen shot done")
    files = new_shots(before)
    check("--screenshot=screen saves a picture", s["shot"]["ok"] and len(files) == 1, (s["shot"], files))
    if files:
        v = keyboard_pixels(files[0], win)
        check("the whole-screen picture has no keyboard in it", v < 0.05, v)
    wait(lambda: read(dump)["visible"], 5, "keyboard back")
    check("the keyboard comes back after the screenshot", read(dump)["visible"])

    # 2. GNOME's screenshot tool: opens with the keyboard hidden, Enter takes the shot
    before = all_shots()
    subprocess.run(kunji + ["--screenshot"], env=kenv, timeout=20)
    wait(lambda: read(dump)["shooting"] and not read(dump)["visible"], 5, "hidden while the tool is open")
    check("keyboard is hidden while GNOME's screenshot tool is open", not read(dump)["visible"])
    time.sleep(1.5)
    ptr.key(RETURN)
    s = wait(lambda: not read(dump)["shooting"] and read(dump), 15, "tool finished")
    files = new_shots(before)
    ok = s["shot"]["ok"] and s["shot"]["where"].startswith("file://")
    check("Enter in the screenshot tool saves a picture", ok and len(files) == 1, (s["shot"], files))
    if ok:
        path = unquote(urlparse(s["shot"]["where"]).path)
        v = keyboard_pixels(path, win)
        check("the screenshot tool's picture has no keyboard in it", v < 0.05, v)
    wait(lambda: read(dump)["visible"], 5, "keyboard back")
    check("the keyboard comes back after the screenshot tool", read(dump)["visible"])

    # 3. Esc closes the tool without a picture, keyboard comes back
    before = all_shots()
    subprocess.run(kunji + ["--screenshot"], env=kenv, timeout=20)
    wait(lambda: read(dump)["shooting"], 5, "tool open")
    time.sleep(1.5)
    ptr.key(ESC)
    s = wait(lambda: not read(dump)["shooting"] and read(dump), 15, "tool closed")
    check("Esc cancels: no picture", not s["shot"]["ok"] and not new_shots(before), s["shot"])
    wait(lambda: read(dump)["visible"], 5, "keyboard back")
    check("the keyboard comes back after Esc", read(dump)["visible"])

    # 4. Kunji's own PrtScn key does the same
    time.sleep(0.8)
    r = read(dump)["keys"]["label:PrtScn"]
    ptr.move(r[0] + r[2] // 2, r[1] + r[3] // 2)
    # (known headless quirk: the first click right after the pointer enters a freshly
    # mapped window can be lost, so wiggle first and allow one retry)
    ptr.nudge(2, 0)
    ptr.nudge(-2, 0)
    time.sleep(0.5)
    for _ in range(2):
        ptr.button(True)
        time.sleep(0.06)
        ptr.button(False)
        try:
            wait(lambda: read(dump)["shooting"] and not read(dump)["visible"], 2.5, "PrtScn hides the keyboard")
            break
        except AssertionError:
            pass
    wait(lambda: read(dump)["shooting"] and not read(dump)["visible"], 1, "PrtScn hides the keyboard")
    check("Kunji's PrtScn key hides the keyboard and opens the tool", True)
    time.sleep(1.5)
    ptr.key(ESC)
    wait(lambda: not read(dump)["shooting"] and read(dump)["visible"], 15, "back after PrtScn")
    check("the keyboard comes back after PrtScn", read(dump)["visible"])

    # 5. a second --screenshot while one is open is ignored (no double hide / lost keyboard)
    subprocess.run(kunji + ["--screenshot"], env=kenv, timeout=20)
    wait(lambda: read(dump)["shooting"], 5, "tool open")
    time.sleep(0.8)
    subprocess.run(kunji + ["--screenshot"], env=kenv, timeout=20)
    time.sleep(0.8)
    ptr.key(ESC)
    wait(lambda: not read(dump)["shooting"], 15, "closed")
    wait(lambda: read(dump)["visible"], 5, "keyboard back")
    time.sleep(1.0)
    check("a second request while the tool is open is ignored", read(dump)["visible"] and not read(dump)["shooting"])

    subprocess.run(kunji + ["--quit"], env=kenv, timeout=20)
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        proc.kill()

    # 6. keyboard not running: --screenshot=screen still works and exits
    before = all_shots()
    r = subprocess.run(kunji + ["--screenshot=screen"], env=dict(os.environ), timeout=30,
                       capture_output=True, text=True)
    check("--screenshot works when the keyboard is closed, and exits",
          r.returncode == 0 and len(new_shots(before)) == 1, (r.returncode, r.stderr[-300:]))

    log.close()
    print(open(os.path.join(E.TMP, "kunji.log")).read()[-1500:])
    bad = [n for n, ok in E.results if not ok]
    print("\n%d passed, %d failed" % (len(E.results) - len(bad), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
