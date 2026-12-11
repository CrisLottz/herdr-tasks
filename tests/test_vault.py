import os
import time
import unittest
from datetime import date

from htasks.vault import Vault, clean, parse_note, task_key

from .helpers import SampleVault


class ParseTests(unittest.TestCase):
    def test_tasks_due_dates_and_fences(self):
        with open(os.path.join(os.path.dirname(__file__), "sample_vault", "projects", "website.md"),
                  encoding="utf-8") as f:
            text = f.read()
        tasks = parse_note(text, "projects/website.md")
        labels = [t.label for t in tasks]
        self.assertEqual(labels, ["Ship the pricing page", "Fix the contact form on phones",
                                  "Write the launch post", "Nested: pick a cover image",
                                  "Ask for a design review"])
        self.assertEqual(tasks[0].due, date(2030, 1, 15))
        self.assertIsNone(tasks[3].due)
        self.assertEqual(tasks[0].note_title, "Company website")  # first alias wins
        self.assertEqual(tasks[0].line, 10)

    def test_block_list_aliases(self):
        tasks = parse_note("---\ntitle: T\naliases:\n  - First\n  - Second\n---\n- [ ] a\n", "t.md")
        self.assertEqual(tasks[0].note_title, "First")

    def test_title_without_aliases_and_no_frontmatter(self):
        self.assertEqual(parse_note("---\ntitle: Plain\n---\n- [ ] a\n", "x.md")[0].note_title, "Plain")
        self.assertEqual(parse_note("- [ ] a\n", "folder/name.md")[0].note_title, "name")

    def test_now_heading_ends_at_same_level(self):
        text = "## Now\n- [ ] a\n### Sub\n- [ ] b\n## Later\n- [ ] c\n"
        flags = [(t.label, t.in_now) for t in parse_note(text, "todo.md", "Now")]
        self.assertEqual(flags, [("a", True), ("b", True), ("c", False)])

    def test_key_ignores_due_date_punctuation_and_links(self):
        a = task_key("Note", "Pay the [[bank|Bank]] bill, today 📅 2030-01-01")
        b = task_key("note", "pay the bank bill today 📅 2031-05-05")
        self.assertEqual(a, b)
        self.assertNotEqual(a, task_key("other", "pay the bank bill today"))

    def test_clean(self):
        self.assertEqual(clean("Fix **this** in [[a/b|B]] and [[c]] 📅 2030-01-01"), "Fix this in B and c")

    def test_empty_and_invalid_due(self):
        tasks = parse_note("- [ ] 📅 2030-01-01\n- [ ] Bad date 📅 2030-02-31\n", "x.md")
        self.assertEqual(len(tasks), 1)
        self.assertIsNone(tasks[0].due)


class VaultTests(unittest.TestCase):
    def test_scan_skips_templates_hidden_dirs_and_order_file(self):
        with SampleVault() as sv:
            v = Vault(sv.cfg)
            v.scan()
            paths = {t.path for t in v.tasks}
            self.assertEqual(paths, {"projects/website.md", "travel.md", "todo.md"})
            self.assertEqual(len(v.tasks), 13)
            self.assertEqual(sum(t.in_now for t in v.tasks), 3)

    def test_rescan_sees_edits_and_deletions(self):
        with SampleVault() as sv:
            v = Vault(sv.cfg)
            v.scan()
            self.assertFalse(v.scan())  # nothing changed
            time.sleep(0.01)
            sv.write("travel.md", "- [ ] Only one now\n")
            self.assertTrue(v.scan())
            self.assertEqual(len([t for t in v.tasks if t.path == "travel.md"]), 1)
            os.remove(sv.path("todo.md"))
            self.assertTrue(v.scan())
            self.assertFalse(any(t.path == "todo.md" for t in v.tasks))

    def test_forget_rereads_an_edit_that_kept_size_and_mtime(self):
        with SampleVault() as sv:
            v = Vault(sv.cfg)
            v.scan()
            st = os.stat(sv.path("travel.md"))
            text = sv.read("travel.md").replace("📅 2030-01-16", "📅 2030-01-17")
            sv.write("travel.md", text)
            os.utime(sv.path("travel.md"), ns=(st.st_atime_ns, st.st_mtime_ns))  # same size, same mtime
            self.assertFalse(v.scan())  # the stamp alone misses it
            v.forget("travel.md")
            self.assertTrue(v.scan())
            hotel = next(t for t in v.tasks if t.label == "Confirm the hotel")
            self.assertEqual(hotel.due, date(2030, 1, 17))

    def test_missing_vault(self):
        with SampleVault() as sv:
            sv.cfg.vault = os.path.join(sv.tmp, "nope")
            v = Vault(sv.cfg)
            v.scan()
            self.assertEqual(v.error, "vault not found")


if __name__ == "__main__":
    unittest.main()
