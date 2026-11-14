"""Screenshot-key takeover and restore, on an in-memory settings store (never your real settings)."""
import os
import sys
import tempfile
import unittest

os.environ["GSETTINGS_BACKEND"] = "memory"   # must be set before Gio is used
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="kunji-hk-")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gi.repository import Gio  # noqa: E402

from kunji import hotkeys as H  # noqa: E402


@unittest.skipUnless(H._have(H.SHELL_KEYS) and H._have(H.MEDIA), "GNOME schemas not installed")
class HotkeysTest(unittest.TestCase):
    def setUp(self):
        self.shell, self.media = Gio.Settings.new(H.SHELL_KEYS), Gio.Settings.new(H.MEDIA)
        self.shell.set_strv("show-screenshot-ui", ["<Shift><Control>s"])
        self.shell.set_strv("screenshot", ["<Shift>Print"])
        self.other = H.BASE + "bolo/"
        self.media.set_strv("custom-keybindings", [self.other])
        if os.path.exists(H.backup_path()):
            os.remove(H.backup_path())

    def ours(self):
        out = {}
        for p in self.media.get_strv("custom-keybindings"):
            s = Gio.Settings.new_with_path(H.CUSTOM, p)
            out[p] = (s.get_string("binding"), s.get_string("command"))
        return out

    def test_install_moves_keys_to_kunji(self):
        H.install("/x/kunji")
        self.assertEqual(self.shell.get_strv("show-screenshot-ui"), [])
        self.assertEqual(self.shell.get_strv("screenshot"), [])
        got = self.ours()
        self.assertIn(self.other, got)
        self.assertIn(("<Shift><Control>s", "/x/kunji --screenshot"), got.values())
        self.assertIn(("<Shift>Print", "/x/kunji --screenshot=screen"), got.values())

    def test_install_twice_keeps_one_set_and_first_backup(self):
        H.install("/x/kunji")
        H.install("/x/kunji")
        self.assertEqual(len(self.ours()), 3)
        H.restore()
        self.assertEqual(self.shell.get_strv("show-screenshot-ui"), ["<Shift><Control>s"])

    def test_restore_gives_keys_back(self):
        H.install("/x/kunji")
        H.restore()
        self.assertEqual(self.shell.get_strv("show-screenshot-ui"), ["<Shift><Control>s"])
        self.assertEqual(self.shell.get_strv("screenshot"), ["<Shift>Print"])
        self.assertEqual(list(self.ours()), [self.other])
        self.assertFalse(os.path.exists(H.backup_path()))


if __name__ == "__main__":
    unittest.main()
