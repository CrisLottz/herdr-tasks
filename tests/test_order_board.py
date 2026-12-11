import os
import unittest
from datetime import date

from htasks import board as B
from htasks.order import END, START, Entry, OrderFile
from htasks.vault import Vault

from .helpers import TODAY, SampleVault


class OrderFileTests(unittest.TestCase):
    def test_load(self):
        with SampleVault() as sv:
            o = OrderFile(sv.path("task_priority.md"))
            o.load()
            self.assertEqual([e.note for e in o.entries], ["travel", "todo", "website"])
            self.assertEqual(o.entries[0].text, "Book flights")

    def test_save_keeps_header_and_tail_and_bumps_updated(self):
        with SampleVault() as sv:
            o = OrderFile(sv.path("task_priority.md"))
            o.load()
            self.assertTrue(o.save(list(reversed(o.entries))))
            text = sv.read("task_priority.md")
            self.assertIn("title: Task priority", text)
            self.assertIn(f"updated: {date.today().isoformat()}", text)
            self.assertIn("Notes after the list stay here.", text)
            body = text.split(START)[1].split(END)[0]
            self.assertEqual(body.strip().splitlines(),
                             ["1. [[website]] — A task that was renamed", "2. [[todo]] — Call the bank",
                              "3. [[travel]] — Book flights"])
            self.assertFalse(o.changed_on_disk())

    def test_same_order_is_not_rewritten(self):
        with SampleVault() as sv:
            o = OrderFile(sv.path("task_priority.md"))
            o.load()
            before = sv.read("task_priority.md")
            self.assertFalse(o.save(o.entries))
            self.assertEqual(sv.read("task_priority.md"), before)

    def test_missing_file_is_created(self):
        with SampleVault() as sv:
            path = sv.path("sub/new_order.md")
            o = OrderFile(path)
            o.load()
            self.assertEqual(o.entries, [])
            o.save([Entry("todo", "Call the bank")])
            self.assertIn("1. [[todo]] — Call the bank", sv.read("sub/new_order.md"))

    def test_crlf_files_stay_crlf(self):
        with SampleVault() as sv:
            path = sv.path("task_priority.md")
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(f"# P\r\n{START}\r\n1. [[a]] - First\r\n{END}\r\n")
            o = OrderFile(path)
            o.load()
            self.assertEqual(o.entries, [Entry("a", "First")])  # a plain hyphen also works
            o.save([Entry("b", "Second"), *o.entries])
            with open(path, "rb") as f:
                raw = f.read()
            self.assertIn(b"\r\n1. [[b]]", raw)
            self.assertNotIn(b"\n\n", raw.replace(b"\r\n", b"X"))

    def test_external_edit_is_detected(self):
        with SampleVault() as sv:
            o = OrderFile(sv.path("task_priority.md"))
            o.load()
            sv.write("task_priority.md", f"{START}\n1. [[todo]] — Call the bank\n{END}\n")
            os.utime(sv.path("task_priority.md"), (1, 1))
            self.assertTrue(o.changed_on_disk())
            self.assertTrue(o.load())
            self.assertEqual(len(o.entries), 1)


class BoardTests(unittest.TestCase):
    def build(self, sv, entries=None):
        v = Vault(sv.cfg)
        v.scan()
        o = OrderFile(sv.path("task_priority.md"))
        o.load()
        return B.build(v.tasks, o.entries if entries is None else entries, TODAY, 7, 14)

    def labels(self, items):
        return [it.task.label if it.task else f"gone:{it.entry.text}" for it in items]

    def test_sections(self):
        with SampleVault() as sv:
            b = self.build(sv)
            self.assertEqual(self.labels(b.sections[B.PRIORITY]),
                             ["Book flights", "Call the bank", "gone:A task that was renamed"])
            self.assertEqual(self.labels(b.sections[B.OVERDUE]), ["Fix the contact form on phones"])
            self.assertEqual(self.labels(b.sections[B.TODAY]), ["Ship the pricing page"])
            self.assertEqual(self.labels(b.sections[B.TOMORROW]), ["Confirm the hotel"])
            self.assertEqual(self.labels(b.sections[B.NEXT]), ["Write the launch post"])
            self.assertEqual(self.labels(b.sections[B.NOW]), ["Ship the pricing page", "Pick up the parcel"])
            self.assertEqual(b.stale, 1)  # Renew passport, overdue since 2029-12-01
            self.assertEqual(b.sections[B.MONTH], [])  # Pack (28/02) is next month: in no section

    def test_this_month_is_after_next_and_before_the_month_ends(self):
        with SampleVault() as sv:
            sv.write("later.md", "- [ ] Renew the domain 📅 2030-01-28\n- [ ] Set up the profile 📅 2030-01-31\n"
                                 "- [ ] Pay the rent 📅 2030-02-01\n- [ ] Order the parts 📅 2030-01-22\n")
            b = self.build(sv)
            self.assertEqual(self.labels(b.sections[B.MONTH]), ["Renew the domain", "Set up the profile"])
            self.assertIn("Order the parts", self.labels(b.sections[B.NEXT]))  # day 7 still belongs to NEXT
            shown = [it.task.label for s in b.sections for it in s if it.task]
            self.assertNotIn("Pay the rent", shown)  # next month

    def test_each_task_once_and_duplicates_pinned_once(self):
        with SampleVault() as sv:
            pins = [Entry("website", "Ship the pricing page"), Entry("website", "ship the pricing page!")]
            b = self.build(sv, pins)
            self.assertEqual(len(b.sections[B.PRIORITY]), 1)
            self.assertEqual(b.sections[B.TODAY], [])

    def test_search(self):
        with SampleVault() as sv:
            v = Vault(sv.cfg)
            v.scan()
            self.assertEqual([t.label for t in B.search(v.tasks, "PRICING ship")],
                             ["Ship the pricing page", "Ship the pricing page"])
            self.assertEqual([t.label for t in B.search(v.tasks, "trips")],
                             ["Renew passport", "Book flights", "Confirm the hotel", "Pack"])  # matches the note's alias
            self.assertEqual(B.search(v.tasks, "  "), [])


if __name__ == "__main__":
    unittest.main()
