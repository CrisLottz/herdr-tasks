import contextlib
import io
import os
import unittest

from htasks import board as B
from htasks import config
from htasks.__main__ import print_board
from htasks.order import END, START, Entry, merge_hidden
from htasks.panel import Panel
from htasks.vault import Vault, has_prefix

from .helpers import TODAY, SampleVault

HOME1, HOME2 = "[[travel]] — Book flights", "[[todo]] — Call the bank"
WORK_A, WORK_B = "[[jobs]] — [WORK] Send the report", "[[jobs]] — [Work] Review the budget"


def pins(sv):
    lines = sv.read("task_priority.md").split(START)[1].split(END)[0].strip().splitlines()
    return [line.split(". ", 1)[1] for line in lines]


def work_vault(sv, *pinned):
    sv.write("jobs.md", "- [ ] [WORK] Send the report 📅 2030-01-15\n- [ ] [Work] Review the budget\n"
                        "- [ ] **[CLIENT]** Call back 📅 2030-01-16\n- [ ] Not about [WORK]\n")
    body = "\n".join(f"{i}. {p}" for i, p in enumerate(pinned, 1))
    sv.write("task_priority.md", f"{START}\n{body}\n{END}\n")
    sv.cfg.only_prefixes = ["[WORK]", "[client]"]


class PrefixTests(unittest.TestCase):
    def test_has_prefix(self):
        self.assertTrue(has_prefix("anything", []))
        self.assertTrue(has_prefix("**[work]** x", ["[WORK]"]))
        self.assertFalse(has_prefix("about [WORK]", ["[WORK]"]))

    def test_scan_and_search_only_see_the_prefixes(self):
        with SampleVault() as sv:
            work_vault(sv)
            v = Vault(sv.cfg)
            v.scan()
            self.assertEqual([t.label for t in v.tasks],
                             ["[WORK] Send the report", "[Work] Review the budget", "[CLIENT] Call back"])
            self.assertEqual(B.search(v.tasks, "bank"), [])

    def test_other_pins_are_not_shown_and_X_keeps_them(self):
        with SampleVault() as sv:
            work_vault(sv, HOME1, WORK_A, "[[jobs]] — [WORK] Renamed", HOME2)
            p = Panel(sv.cfg, today=TODAY)
            self.assertEqual([it.gone for it in p.items(B.PRIORITY)], [False, True])
            p.on_key("X")
            self.assertEqual(pins(sv), [HOME1, WORK_A, HOME2])

    def test_reorder_pin_and_unpin_keep_the_other_pins_in_place(self):
        with SampleVault() as sv:
            work_vault(sv, WORK_A, HOME1, WORK_B, HOME2)
            p = Panel(sv.cfg, today=TODAY)
            p.on_key("J")
            self.assertEqual(pins(sv), [WORK_B, HOME1, WORK_A, HOME2])
            p.unpin(0)
            self.assertEqual(pins(sv), [HOME1, WORK_A, HOME2])
            budget = next(t for t in p.vault.tasks if "budget" in t.text)
            p.pin(budget, 0)
            self.assertEqual(pins(sv), [HOME1, WORK_B, WORK_A, HOME2])
            self.assertEqual(len(p.items(B.PRIORITY)), 2)

    def test_closing_a_task_keeps_the_other_pins(self):
        with SampleVault() as sv:
            work_vault(sv, HOME1, WORK_A, HOME2)
            p = Panel(sv.cfg, today=TODAY)
            p.close(p.items(B.PRIORITY)[0].task)
            self.assertEqual(pins(sv), [HOME1, HOME2])

    def test_merge_adds_at_the_end_when_nothing_follows(self):
        a, b, x, y = (Entry("n", t) for t in "abxy")
        self.assertEqual(merge_hidden([x, a, y], [a], [a, b]), [x, a, y, b])
        self.assertEqual(merge_hidden([x, y], [], [a]), [x, y, a])
        self.assertEqual(merge_hidden([a, b], [a, b], [b, a]), [b, a])

    def test_list_command_leaves_out_other_pins(self):
        with SampleVault() as sv:
            work_vault(sv, HOME1, WORK_A)
            out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
            with contextlib.redirect_stdout(out):
                print_board(sv.cfg)
            out.seek(0)
            text = out.read()
            self.assertIn("== priority (1)", text)
            self.assertNotIn("(gone)", text)

    def test_config_accepts_a_single_string(self):
        with SampleVault() as sv:
            path = os.path.join(sv.tmp, "config.toml")
            with open(path, "w", encoding="utf-8") as f:
                f.write('only_prefixes = "[WORK]"\n')
            self.assertEqual(config.load(path).only_prefixes, ["[WORK]"])


if __name__ == "__main__":
    unittest.main()
