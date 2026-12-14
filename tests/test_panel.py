import unittest

from htasks import board as B
from htasks.order import END, START
from htasks.panel import Panel
from htasks.term import Mouse
from htasks.ui import width

from .helpers import TODAY, SampleVault


def order_lines(sv):
    return sv.read("task_priority.md").split(START)[1].split(END)[0].strip().splitlines()


def row_of(panel, wanted):
    """Screen row whose hit is `wanted` (render first)."""
    return next(r for r, h in panel.hits.items() if h == wanted)


class PanelKeyTests(unittest.TestCase):
    def test_render_fits_the_pane(self):
        with SampleVault() as sv:
            for lang in ("en", "es"):
                sv.cfg.lang = lang
                p = Panel(sv.cfg, today=TODAY)
                for w, h in ((40, 30), (24, 8), (80, 50)):
                    lines = p.render(w, h)
                    self.assertEqual(len(lines), h)
                    self.assertTrue(all(width(l) <= max(24, w) for l in lines), (w, h))

    def test_pin_reorder_unpin_with_keys(self):
        with SampleVault() as sv:
            p = Panel(sv.cfg, today=TODAY)
            p.on_key("tab")  # PRIORITY -> OVERDUE
            self.assertEqual(p.section, B.OVERDUE)
            p.on_key("p")    # pin "Fix the contact form"
            self.assertEqual(order_lines(sv)[-1], "4. [[website]] — Fix the **contact form** on [[mobile|phones]]")
            p.section, p.sel[B.PRIORITY] = B.PRIORITY, 3
            p.on_key("shift-up")
            p.on_key("K")
            self.assertEqual(order_lines(sv)[1], "2. [[website]] — Fix the **contact form** on [[mobile|phones]]")
            self.assertEqual(p.sel[B.PRIORITY], 1)  # the selection follows the task
            p.on_key("x")
            self.assertEqual(len(order_lines(sv)), 3)
            p.on_key("X")    # drop the gone entry
            self.assertEqual(order_lines(sv), ["1. [[travel]] — Book flights", "2. [[todo]] — Call the bank"])

    def test_reorder_outside_priority_only_warns(self):
        with SampleVault() as sv:
            p = Panel(sv.cfg, today=TODAY)
            before = sv.read("task_priority.md")
            p.section = B.TODAY
            p.on_key("shift-down")
            self.assertEqual(sv.read("task_priority.md"), before)

    def test_search_and_pin(self):
        with SampleVault() as sv:
            p = Panel(sv.cfg, today=TODAY)
            p.on_key("/")
            for ch in "piano":
                p.on_key(ch)
            self.assertEqual([t.label for t in p.search["results"]], ["Learn the piano"])
            p.on_key("enter")
            self.assertIsNone(p.search)
            self.assertEqual(order_lines(sv)[-1], "4. [[todo]] — Learn the piano")

    def test_hidden_mode_hides_texts(self):
        with SampleVault() as sv:
            sv.cfg.start_hidden = True
            p = Panel(sv.cfg, today=TODAY)
            screen = "\n".join(p.render(50, 30))
            self.assertNotIn("Book flights", screen)
            p.on_key("h")
            self.assertIn("Book flights", "\n".join(p.render(50, 30)))

    def test_quit_keys(self):
        with SampleVault() as sv:
            p = Panel(sv.cfg, today=TODAY)
            self.assertFalse(p.on_key("q"))
            self.assertFalse(p.on_key("ctrl-c"))

    def test_no_vault_configured(self):
        with SampleVault() as sv:
            sv.cfg.vault = ""
            p = Panel(sv.cfg, today=TODAY)
            self.assertIn("No vault configured.", "\n".join(p.render(60, 20)))


class PanelMouseTests(unittest.TestCase):
    def test_drag_within_priority(self):
        with SampleVault() as sv:
            p = Panel(sv.cfg, today=TODAY)
            p.render(50, 40)
            first, third = row_of(p, ("item", B.PRIORITY, 0)), row_of(p, ("item", B.PRIORITY, 2))
            p.on_mouse(Mouse("press", 0, 5, first))
            p.on_mouse(Mouse("drag", 0, 5, first + 1))
            p.render(50, 40)
            end = row_of(p, ("priority-end",))  # drop zone after the last task
            p.on_mouse(Mouse("drag", 0, 5, end))
            p.on_mouse(Mouse("release", 0, 5, end))
            self.assertEqual(order_lines(sv)[-1], "3. [[travel]] — Book flights")
            self.assertGreater(end, third)

    def test_drag_from_another_section_pins_at_drop_row(self):
        with SampleVault() as sv:
            p = Panel(sv.cfg, today=TODAY)
            p.render(50, 40)
            src = row_of(p, ("item", B.TODAY, 0))
            p.on_mouse(Mouse("press", 0, 5, src))
            p.render(50, 40)  # pressing focuses TODAY, the layout may move
            p.on_mouse(Mouse("drag", 0, 5, src + 1))
            p.render(50, 40)
            dst = row_of(p, ("item", B.PRIORITY, 1))
            p.on_mouse(Mouse("drag", 0, 5, dst))
            p.on_mouse(Mouse("release", 0, 5, dst))
            self.assertEqual(order_lines(sv)[1], "2. [[website]] — Ship the pricing page")
            self.assertEqual(p.section, B.PRIORITY)

    def test_click_selects_and_double_click_expands(self):
        with SampleVault() as sv:
            p = Panel(sv.cfg, today=TODAY)
            p.render(50, 40)
            row = row_of(p, ("item", B.PRIORITY, 1))
            p.on_mouse(Mouse("press", 0, 10, row))
            p.on_mouse(Mouse("release", 0, 10, row))
            self.assertEqual(p.sel[B.PRIORITY], 1)
            self.assertFalse(p.expanded)
            p.on_mouse(Mouse("press", 0, 10, row))
            self.assertTrue(p.expanded)

    def test_click_on_header_focuses_section_and_wheel_moves(self):
        with SampleVault() as sv:
            p = Panel(sv.cfg, today=TODAY)
            p.render(50, 40)
            p.on_mouse(Mouse("press", 0, 2, row_of(p, ("header", B.NOW))))
            self.assertEqual(p.section, B.NOW)
            p.render(50, 40)
            p.on_mouse(Mouse("wheel-down", 0, 2, row_of(p, ("header", B.NOW))))
            self.assertEqual(p.sel[B.NOW], 1)

    def test_prompt_buttons(self):
        with SampleVault() as sv:
            p = Panel(sv.cfg, today=TODAY)
            answers = []
            p.answer = answers.append
            p.prompt = ("push", "question")
            lines = p.render(50, 30)
            self.assertIn("[y yes]", lines[-1])
            p.on_mouse(Mouse("press", 0, 2, len(lines) - 1))
            p.on_mouse(Mouse("press", 0, 40, len(lines) - 1))
            self.assertEqual(answers, [True, False])


if __name__ == "__main__":
    unittest.main()
