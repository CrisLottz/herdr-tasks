import unittest

from htasks.term import Mouse, VTParser
from htasks.ui import RESET, fit, pad, width, wrap


class VTParserTests(unittest.TestCase):
    def test_keys(self):
        p = VTParser()
        self.assertEqual(p.feed("\x1b[A\x1b[B\x1bOC\x1b[Z\t\rq\x7f"),
                         ["up", "down", "right", "shift-tab", "tab", "enter", "q", "backspace"])
        self.assertEqual(p.feed("\x1b[1;2A\x1b[1;2B\x1b[1;5A\x1b[3~\x1b[5~"),
                         ["shift-up", "shift-down", "up", "delete", "pageup"])

    def test_sgr_mouse(self):
        p = VTParser()
        self.assertEqual(p.feed("\x1b[<0;5;3M\x1b[<32;6;4M\x1b[<0;6;4m\x1b[<64;1;1M\x1b[<65;1;1M"),
                         [Mouse("press", 0, 4, 2), Mouse("drag", 0, 5, 3), Mouse("release", 0, 5, 3),
                          Mouse("wheel-up", 0, 0, 0), Mouse("wheel-down", 0, 0, 0)])

    def test_sequence_split_across_reads(self):
        p = VTParser()
        self.assertEqual(p.feed("a\x1b[<0;1"), ["a"])
        self.assertEqual(p.feed("0;2M"), [Mouse("press", 0, 9, 1)])
        self.assertEqual(p.feed("\x1b"), [])
        self.assertEqual(p.feed("[A"), ["up"])

    def test_lone_escape(self):
        p = VTParser()
        self.assertEqual(p.feed("\x1b"), [])
        self.assertEqual(p.flush(), ["esc"])
        self.assertEqual(p.feed("\x1bx"), ["esc", "x"])


class WidthTests(unittest.TestCase):
    def test_width_counts_cells(self):
        self.assertEqual(width("abc"), 3)
        self.assertEqual(width("📅 1"), 4)
        self.assertEqual(width("\x1b[1mé\x1b[0m"), 1)
        self.assertEqual(width("é"), 1)  # e + combining accent

    def test_fit_never_splits_a_wide_char(self):
        self.assertEqual(fit("ab📅cd", 3), "ab" + RESET)
        self.assertEqual(width(pad("ab📅cd", 3)), 3)
        self.assertEqual(width(pad("x", 5)), 5)

    def test_wrap(self):
        self.assertEqual(wrap("one two three four", 9), ["one two", "three", "four"])
        self.assertEqual(wrap("abcdefghij", 4), ["abcd", "efgh", "ij"])
        self.assertEqual(wrap("", 5), [""])


if __name__ == "__main__":
    unittest.main()
