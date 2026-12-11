"""Moving tasks between PRIORITY, TODAY and TOMORROW, which rewrites due dates in the notes."""

import unittest
from datetime import date, timedelta

from htasks import board as B
from htasks.order import END, START
from htasks.panel import Panel
from htasks.term import Mouse
from htasks.ui import RED, YELLOW
from htasks.vault import Vault, set_due

from .helpers import TODAY, SampleVault

TOMORROW = TODAY + timedelta(days=1)


def order_lines(sv):
    return sv.read("task_priority.md").split(START)[1].split(END)[0].strip().splitlines()


def row_of(panel, wanted):
    return next(r for r, h in panel.hits.items() if h == wanted)


def labels(panel, section):
    return [it.task.label if it.task else None for it in panel.items(section)]


def task(sv, label):
    v = Vault(sv.cfg)
    v.scan()
    return next(t for t in v.tasks if t.label == label)


class SetDueTests(unittest.TestCase):
    def test_replaces_the_date_and_touches_nothing_else(self):
        with SampleVault() as sv:
            before = sv.read("projects/website.md")
            self.assertTrue(set_due(sv.root, task(sv, "Write the launch post"), TOMORROW))
            after = sv.read("projects/website.md")
            self.assertIn("- [ ] Write the launch post 📅 2030-01-16\n", after)
            self.assertIn(f"updated: {date.today().isoformat()}\n", after)
            changed = [(a, b) for a, b in zip(before.splitlines(), after.splitlines()) if a != b]
            self.assertEqual(len(changed), 2)  # the task line and `updated:`

    def test_adds_a_date_to_an_undated_task(self):
        with SampleVault() as sv:
            self.assertTrue(set_due(sv.root, task(sv, "Ask for a design review"), TODAY))
            self.assertIn("* [ ] Ask for a design review 📅 2030-01-15\n", sv.read("projects/website.md"))

    def test_keeps_windows_line_endings_and_the_task_key(self):
        with SampleVault() as sv:
            with open(sv.path("crlf.md"), "w", encoding="utf-8", newline="") as f:
                f.write("# CRLF\r\n\r\n- [ ] Water the plants 📅 2030-01-10\r\n- [ ] Other\r\n")
            t = task(sv, "Water the plants")
            self.assertTrue(set_due(sv.root, t, TODAY))
            self.assertEqual(sv.read("crlf.md"),
                             "# CRLF\r\n\r\n- [ ] Water the plants 📅 2030-01-15\r\n- [ ] Other\r\n")
            self.assertEqual(task(sv, "Water the plants").key, t.key)  # pins survive a new date

    def test_finds_the_task_after_lines_moved_and_refuses_when_it_is_gone(self):
        with SampleVault() as sv:
            t = task(sv, "Pack")
            sv.write("travel.md", "---\ntitle: Travel\n---\nnew line\n- [ ] Pack 📅 2030-02-28\n")
            self.assertTrue(set_due(sv.root, t, TODAY))
            self.assertIn("- [ ] Pack 📅 2030-01-15", sv.read("travel.md"))
            sv.write("travel.md", "- [x] Pack 📅 2030-01-15\n")
            self.assertFalse(set_due(sv.root, t, TOMORROW))
            self.assertEqual(sv.read("travel.md"), "- [x] Pack 📅 2030-01-15\n")


class MoveTests(unittest.TestCase):
    def panel(self, sv, **cfg):
        for k, v in cfg.items():
            setattr(sv.cfg, k, v)
        return Panel(sv.cfg, today=TODAY)

    def test_section_order_comes_from_the_config(self):
        with SampleVault() as sv:
            p = self.panel(sv, sections=["priority", "today", "tomorrow", "next", "overdue"], now_note="")
            p.render(50, 40)
            rows = sorted((r, h[1]) for r, h in p.hits.items() if h[0] == "header")
            self.assertEqual([s for _, s in rows], [B.PRIORITY, B.TODAY, B.TOMORROW, B.NEXT, B.OVERDUE])

    def test_count_has_its_own_colour_and_overdue_shows_in_the_header(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            lines = p.render(50, 40)
            today = lines[row_of(p, ("header", B.TODAY))]
            self.assertIn(f"{YELLOW}", today.split("TODAY")[1])
            overdue = lines[row_of(p, ("header", B.OVERDUE))]
            self.assertIn(f"{RED}", overdue.split("OVERDUE")[1])
            self.assertIn("⚠ 2", lines[0])  # every overdue task, the one older than 14 days included

    def test_pin_with_priority_is_today_sets_today(self):
        with SampleVault() as sv:
            p = self.panel(sv, priority_is_today=True)
            p.section, p.sel[B.NEXT] = B.NEXT, 0
            p.on_key("p")
            self.assertIn("- [ ] Write the launch post 📅 2030-01-15", sv.read("projects/website.md"))
            self.assertEqual(order_lines(sv)[-1], "4. [[website]] — Write the launch post")
            self.assertEqual(p.touched, {"projects/website.md"})

    def test_pin_without_the_option_keeps_the_date(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            p.section, p.sel[B.NEXT] = B.NEXT, 0
            p.on_key("p")
            self.assertIn("Write the launch post 📅 2030-01-20", sv.read("projects/website.md"))
            self.assertEqual(p.touched, set())

    def test_send_from_priority_to_tomorrow_unpins_and_redates(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            p.send(p.items(B.PRIORITY)[0], B.TOMORROW)  # Book flights, overdue since 12/01
            self.assertNotIn("Book flights", " ".join(order_lines(sv)))
            self.assertIn("- [ ] Book flights 📅 2030-01-16", sv.read("travel.md"))
            self.assertIn("Book flights", labels(p, B.TOMORROW))
            self.assertEqual((p.section, labels(p, B.TOMORROW)[p.sel[B.TOMORROW]]), (B.TOMORROW, "Book flights"))

    def test_send_from_tomorrow_to_today(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            p.send(p.items(B.TOMORROW)[0], B.TODAY)
            self.assertEqual(labels(p, B.TOMORROW), [])
            self.assertIn("Confirm the hotel", labels(p, B.TODAY))

    def test_shift_keys(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            p.section, p.sel[B.OVERDUE] = B.OVERDUE, 0
            p.on_key(">")  # overdue -> tomorrow
            self.assertIn("contact form** on [[mobile|phones]] 📅 2030-01-16", sv.read("projects/website.md"))
            self.assertEqual(p.section, B.TOMORROW)  # the cursor follows the task
            p.on_key("<")  # tomorrow -> today
            self.assertIn("phones]] 📅 2030-01-15", sv.read("projects/website.md"))
            self.assertEqual(p.section, B.TODAY)
            p.on_key("<")  # never before today
            self.assertIn("phones]] 📅 2030-01-15", sv.read("projects/website.md"))

    def test_shift_out_of_priority_when_it_means_today(self):
        with SampleVault() as sv:
            p = self.panel(sv, priority_is_today=True)
            p.section, p.sel[B.PRIORITY] = B.PRIORITY, 1  # Call the bank (undated)
            p.on_key(">")
            self.assertNotIn("Call the bank", " ".join(order_lines(sv)))
            self.assertIn("Call the bank 📅 2030-01-16", sv.read("todo.md"))

    def test_drag_today_to_tomorrow_header(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            p.render(50, 40)
            src = row_of(p, ("item", B.TODAY, 0))
            p.on_mouse(Mouse("press", 0, 5, src))
            p.render(50, 40)
            p.on_mouse(Mouse("drag", 0, 5, src + 1))
            p.render(50, 40)
            dst = row_of(p, ("header", B.TOMORROW))
            p.on_mouse(Mouse("drag", 0, 5, dst))
            self.assertEqual(p.drag["target"], (B.TOMORROW, 0))
            p.on_mouse(Mouse("release", 0, 5, dst))
            self.assertIn("Ship the pricing page 📅 2030-01-16", sv.read("projects/website.md"))
            self.assertEqual(labels(p, B.TODAY), [])

    def test_drop_on_next_changes_nothing(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            before = sv.read("projects/website.md"), sv.read("task_priority.md")
            p.render(50, 40)
            src = row_of(p, ("item", B.TODAY, 0))
            p.on_mouse(Mouse("press", 0, 5, src))
            p.render(50, 40)
            p.on_mouse(Mouse("drag", 0, 5, src + 1))
            p.render(50, 40)
            dst = row_of(p, ("header", B.NEXT))
            p.on_mouse(Mouse("drag", 0, 5, dst))
            p.on_mouse(Mouse("release", 0, 5, dst))
            self.assertEqual((sv.read("projects/website.md"), sv.read("task_priority.md")), before)
            self.assertEqual(p.flash[0], p.t["no_drop"])

    def test_old_overdue_tasks_open_with_v_or_a_click(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            self.assertEqual([it.task.label for it in p.board.stale_items], ["Renew passport"])
            lines = p.render(50, 40)
            self.assertIn("⚠ 2", lines[0])  # 1 recent + 1 older than 14 days
            row = row_of(p, ("stale",))
            overdue_rows = [r for r, h in p.hits.items() if h[:2] in (("header", B.OVERDUE), ("item", B.OVERDUE))]
            self.assertEqual(row, max(overdue_rows) + 1)  # right under OVERDUE
            self.assertEqual(labels(p, B.OVERDUE), ["Fix the contact form on phones"])
            p.on_key("v")
            self.assertEqual((p.section, p.sel[B.OVERDUE]), (B.OVERDUE, 0))
            self.assertEqual(labels(p, B.OVERDUE), ["Renew passport", "Fix the contact form on phones"])
            p.on_key(">")  # an old one can be re-dated like any other
            self.assertIn("- [ ] Renew passport 📅 2030-01-16", sv.read("travel.md"))
            self.assertEqual(p.board.stale, 0)
            self.assertIn("Renew passport", labels(p, B.TOMORROW))

    def test_click_on_the_old_overdue_line_toggles_it(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            p.render(50, 40)
            p.on_mouse(Mouse("press", 0, 3, row_of(p, ("stale",))))
            self.assertTrue(p.show_stale)
            self.assertIn("Renew passport", labels(p, B.OVERDUE))
            p.render(50, 40)
            p.on_mouse(Mouse("press", 0, 3, row_of(p, ("stale",))))
            self.assertFalse(p.show_stale)
            self.assertNotIn("Renew passport", labels(p, B.OVERDUE))

    def test_note_changed_elsewhere_is_not_touched(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            item = p.items(B.TOMORROW)[0]
            sv.write("travel.md", "- [ ] Confirm the hotel booking 📅 2030-01-16\n")
            p.send(item, B.TODAY)
            self.assertEqual(sv.read("travel.md"), "- [ ] Confirm the hotel booking 📅 2030-01-16\n")
            self.assertEqual(p.flash[0], p.t["changed_elsewhere"])


if __name__ == "__main__":
    unittest.main()
