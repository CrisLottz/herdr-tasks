import unittest
from unittest import mock

from htasks import herdr


class PlacementTests(unittest.TestCase):
    def test_wide_pane_gets_a_column_on_its_right(self):
        direction, ratio = herdr.placement({"width": 120})
        self.assertEqual(direction, "right")
        self.assertEqual(round(120 * (1 - ratio)), herdr.PANEL_COLS)

    def test_narrow_pane_and_dashboard_stack_below(self):
        self.assertEqual(herdr.placement({"width": 60}), ("down", 0.5))
        self.assertEqual(herdr.placement({"width": 200}, is_dashboard=True), ("down", 0.5))

    def test_selected_pane_is_the_focused_one(self):
        panes = [{"pane_id": "a", "tab_id": "t", "focused": False},
                 {"pane_id": "b", "tab_id": "t", "focused": True}]
        with mock.patch.object(herdr, "_current_pane", return_value="a"):
            self.assertEqual(herdr._selected_pane(panes)["pane_id"], "b")
            panes[1]["focused"] = False
            self.assertEqual(herdr._selected_pane(panes)["pane_id"], "a")


if __name__ == "__main__":
    unittest.main()
