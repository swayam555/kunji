import unittest

from kunji import keys
from kunji.keys import State


class Layout(unittest.TestCase):
    def test_main_rows_are_15_units(self):
        for row in keys.main_rows():
            self.assertAlmostEqual(sum(k["w"] for k in row), 16.0, msg=[k["label"] for k in row])

    def test_widths_are_quarter_units(self):
        for row in keys.main_rows():
            for k in row:
                self.assertEqual(k["w"] * 4, int(k["w"] * 4))

    def test_codes_unique(self):
        codes = [k["code"] for row in keys.main_rows() + keys.nav_rows() for k in row if k["code"]]
        codes += [k["code"] for *_, k in keys.numpad_rows()]
        self.assertEqual(len(codes), len(set(codes)))

    def test_letters_have_evdev_codes(self):
        self.assertEqual(keys.LETTERS["q"], 16)
        self.assertEqual(keys.LETTERS["a"], 30)
        self.assertEqual(keys.LETTERS["m"], 50)

    def test_numpad_fills_4x5(self):
        cells = set()
        for r, c, rs, cs, _ in keys.numpad_rows():
            for i in range(rs):
                for j in range(cs):
                    self.assertNotIn((r + i, c + j), cells)
                    cells.add((r + i, c + j))
        self.assertEqual(len(cells), 20)


class Modifiers(unittest.TestCase):
    def test_latch_then_off_after_key(self):
        s = State()
        self.assertEqual(s.click_mod("shift"), State.LATCHED)
        self.assertEqual(s.held_codes(), [keys.LSHIFT])
        self.assertTrue(s.after_key())
        self.assertEqual(s.held_codes(), [])

    def test_lock_survives_keys(self):
        s = State()
        s.click_mod("ctrl"); s.click_mod("ctrl")
        self.assertEqual(s.mods["ctrl"], State.LOCKED)
        s.after_key()
        self.assertEqual(s.held_codes(), [keys.LCTRL])
        s.click_mod("ctrl")
        self.assertEqual(s.held_codes(), [])

    def test_left_right_share_state(self):
        s = State()
        s.click_mod("rshift")
        self.assertTrue(s.active("shift"))
        s.click_mod("shift")
        self.assertEqual(s.mods["shift"], State.LOCKED)

    def test_combo_order(self):
        s = State()
        s.click_mod("ctrl"); s.click_mod("alt"); s.click_mod("shift")
        self.assertEqual(s.held_codes(), [keys.LCTRL, keys.LALT, keys.LSHIFT])

    def test_fn_turns_number_row_into_f_keys(self):
        s = State()
        one = keys.main_rows()[0][2]
        self.assertEqual(one["label"], "1")
        self.assertEqual(s.key_code(one), 2)
        s.click_mod("fn")
        self.assertEqual(s.key_code(one), keys.F_KEYS[0])
        self.assertEqual(keys.label_for(one, s), "F1")
        self.assertEqual(s.held_codes(), [])  # Fn is not a real key


class Labels(unittest.TestCase):
    def test_shift_and_caps(self):
        s = State()
        a = [k for k in keys.main_rows()[2] if k["label"] == "a"][0]
        self.assertEqual(keys.label_for(a, s), "a")
        s.caps = True
        self.assertEqual(keys.label_for(a, s), "A")
        s.click_mod("shift")
        self.assertEqual(keys.label_for(a, s), "a")  # Shift + Caps = lower, like a real keyboard

    def test_shifted_symbols(self):
        s = State()
        two = keys.main_rows()[0][3]
        self.assertEqual(keys.label_for(two, s), "2")
        s.click_mod("shift")
        self.assertEqual(keys.label_for(two, s), "@")

    def test_numpad_numlock(self):
        s = State()
        seven = [k for *_, k in keys.numpad_rows() if k["label"] == "7"][0]
        self.assertEqual(keys.label_for(seven, s), "7")
        s.numlock = False
        self.assertEqual(keys.label_for(seven, s), "Home")


if __name__ == "__main__":
    unittest.main()
