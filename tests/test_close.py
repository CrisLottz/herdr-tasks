"""Closing a task: `c` or a click on its [ ], one question, then the line is marked done,
the task leaves PRIORITY, and the change is committed and pushed without a second question."""

import os
import re
import shutil
import subprocess
import time
import unittest
from datetime import date

from htasks import board as B
from htasks.gitsync import RemoteState
from htasks.order import END, START
from htasks.panel import Panel
from htasks.term import Mouse
from htasks.vault import Vault, close_task

from .helpers import TODAY, SampleVault

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def order_lines(sv):
    return sv.read("task_priority.md").split(START)[1].split(END)[0].strip().splitlines()


def row_of(panel, wanted):
    return next(r for r, h in panel.hits.items() if h == wanted)


def labels(panel, section):
    return [it.task.label if it.task else None for it in panel.items(section)]


def task_list(sv):
    v = Vault(sv.cfg)
    v.scan()
    return v.tasks


def task(sv, label):
    return next(t for t in task_list(sv) if t.label == label)


def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, encoding="utf-8",
                          check=True).stdout


class FakeRepo:
    """Stands in for gitsync.Repo: records what the panel asks it to commit and push."""

    def __init__(self):
        self.pushes = []
        self.messages = []

    def file_dirty(self, extra=()):
        return True

    def commit_push(self, extra=(), message=None):
        self.pushes.append(sorted(extra))
        self.messages.append(message)
        return "pushed"


class CloseTaskTests(unittest.TestCase):
    def test_marks_the_line_done_and_keeps_its_due_date(self):
        with SampleVault() as sv:
            before = sv.read("projects/website.md")
            self.assertTrue(close_task(sv.root, task(sv, "Write the launch post"), TODAY))
            after = sv.read("projects/website.md")
            self.assertIn("- [x] Write the launch post 📅 2030-01-20 ✅ 2030-01-15\n", after)
            self.assertIn(f"updated: {date.today().isoformat()}\n", after)
            changed = [(a, b) for a, b in zip(before.splitlines(), after.splitlines()) if a != b]
            self.assertEqual(len(changed), 2)  # the task line and `updated:`
            self.assertNotIn("Write the launch post", [t.label for t in task_list(sv)])

    def test_other_list_markers_nesting_and_no_updated_field(self):
        with SampleVault() as sv:
            sv.cfg.updated_field = ""
            self.assertTrue(close_task(sv.root, task(sv, "Ask for a design review"), TODAY, ""))
            self.assertTrue(close_task(sv.root, task(sv, "Nested: pick a cover image"), TODAY, ""))
            after = sv.read("projects/website.md")
            self.assertIn("\n* [x] Ask for a design review ✅ 2030-01-15\n", after)
            self.assertIn("\n  - [x] Nested: pick a cover image ✅ 2030-01-15\n", after)
            self.assertIn("updated: 2030-01-01\n", after)  # left alone when the field is off

    def test_keeps_windows_line_endings_and_a_block_link_last(self):
        with SampleVault() as sv:
            with open(sv.path("crlf.md"), "w", encoding="utf-8", newline="") as f:
                f.write("# CRLF\r\n\r\n- [ ] Water the plants 📅 2030-01-10 ^water\r\n- [ ] Other\r\n")
            self.assertTrue(close_task(sv.root, task(sv, "Water the plants ^water"), TODAY))
            self.assertEqual(sv.read("crlf.md"),
                             "# CRLF\r\n\r\n- [x] Water the plants 📅 2030-01-10 ✅ 2030-01-15 ^water\r\n"
                             "- [ ] Other\r\n")

    def test_a_moved_line_is_found_but_an_edited_one_is_refused(self):
        with SampleVault() as sv:
            t = task(sv, "Pack")
            sv.write("travel.md", "---\ntitle: Travel\n---\nnew line\n- [ ] Pack 📅 2030-02-28\n")
            self.assertTrue(close_task(sv.root, t, TODAY))  # same line, moved down: fine
            self.assertIn("- [x] Pack 📅 2030-02-28 ✅ 2030-01-15", sv.read("travel.md"))
            for edited in ("- [ ] Pack 📅 2030-03-01\n",       # new due date
                           "- [ ] Pack **light** 📅 2030-02-28\n",  # reworded
                           "- [x] Pack 📅 2030-02-28\n"):     # closed elsewhere
                sv.write("travel.md", edited)
                self.assertFalse(close_task(sv.root, t, TODAY))
                self.assertEqual(sv.read("travel.md"), edited)

    def test_the_scanned_line_wins_over_an_identical_twin(self):
        with SampleVault() as sv:
            sv.write("twins.md", "- [ ] Same\n- [ ] Same\n")
            second = [t for t in task_list(sv) if t.path == "twins.md"][1]
            self.assertTrue(close_task(sv.root, second, TODAY))
            self.assertEqual(sv.read("twins.md"), "- [ ] Same\n- [x] Same ✅ 2030-01-15\n")


class ClosePanelTests(unittest.TestCase):
    def panel(self, sv, repo=True):
        p = Panel(sv.cfg, today=TODAY)
        if repo:
            p.repo = FakeRepo()
            # Run git jobs inline, through the same queue the worker thread uses.
            p._start = lambda name, fn: p._jobs.put((name, True, fn()))
        return p

    def test_c_asks_then_y_closes_unpins_and_pushes(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            p.on_key("c")  # PRIORITY 1: Book flights (travel.md)
            self.assertEqual(p.prompt[0], "close")
            screen = "\n".join(ANSI.sub("", l) for l in p.render(50, 30))
            self.assertIn("close “Book flights”?", screen)
            self.assertIn("[y yes] [n cancel]", screen)
            self.assertIn("- [ ] Book flights", sv.read("travel.md"))  # nothing written before y
            p.on_key("y")
            self.assertIn("- [x] Book flights 📅 2030-01-12 ✅ 2030-01-15\n", sv.read("travel.md"))
            self.assertEqual(order_lines(sv), ["1. [[todo]] — Call the bank",
                                               "2. [[website]] — A task that was renamed"])
            self.assertEqual(p.repo.pushes, [["travel.md"]])  # no second question
            self.assertEqual(p.repo.messages, ["Close task: Book flights"])
            self.assertIsNone(p.prompt)
            p._collect_jobs()
            self.assertEqual(p.flash[0], "pushed")
            self.assertEqual(p.touched, set())
            self.assertNotIn("Book flights", labels(p, B.PRIORITY) + labels(p, B.OVERDUE))
            self.assertEqual((p.section, p.sel[B.PRIORITY]), (B.PRIORITY, 0))  # now on Call the bank

    def test_close_an_unpinned_task_leaves_priority_alone(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            before = sv.read("task_priority.md")
            p.section = B.TODAY
            p.on_key("c")
            p.on_key("Y")
            self.assertIn("- [x] Ship the pricing page 📅 2030-01-15 ✅ 2030-01-15", sv.read("projects/website.md"))
            self.assertEqual(sv.read("task_priority.md"), before)
            self.assertEqual(labels(p, B.TODAY), [])
            self.assertEqual(p.repo.pushes, [["projects/website.md"]])

    def test_n_and_esc_change_nothing(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            files = sv.read("travel.md"), sv.read("task_priority.md")
            p.on_key("c")
            p.on_key("n")
            self.assertIsNone(p.prompt)
            self.assertEqual(p.flash[0], p.t["not_closed"])
            p.on_key("c")
            self.assertTrue(p.on_key("esc"))  # Esc cancels the question; it does not quit
            self.assertIsNone(p.prompt)
            self.assertEqual((sv.read("travel.md"), sv.read("task_priority.md")), files)
            self.assertEqual(p.repo.pushes, [])

    def test_hidden_texts_stay_hidden_in_the_question(self):
        with SampleVault() as sv:
            sv.cfg.start_hidden = True
            sv.cfg.lang = "es"
            p = self.panel(sv)
            p.on_key("c")
            footer = [ANSI.sub("", l) for l in p.render(50, 30)[-2:]]
            self.assertEqual(footer[0].strip(), "¿cerrar «••••••••••»?")
            self.assertIn("[y sí] [n cancelar]", footer[1])

    def test_long_text_is_cut_to_fit_the_question_line(self):
        with SampleVault() as sv:
            sv.write("long.md", "- [ ] " + "word " * 30 + "end\n")
            p = self.panel(sv)
            p.ask_close(task(sv, ("word " * 30 + "end").strip()))
            question = ANSI.sub("", p.render(42, 30)[-2])
            self.assertTrue(question.endswith("…”?"), question)
            self.assertLessEqual(len(question), 42)

    def test_line_changed_since_the_scan_writes_nothing(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            p.on_key("c")  # Book flights
            sv.write("travel.md", "- [ ] Book flights to Lima 📅 2030-01-12\n")
            p.on_key("y")
            self.assertEqual(sv.read("travel.md"), "- [ ] Book flights to Lima 📅 2030-01-12\n")
            self.assertIn("1. [[travel]] — Book flights", order_lines(sv))  # still pinned
            self.assertEqual(p.flash[0], p.t["changed_elsewhere"])
            self.assertEqual(p.repo.pushes, [])

    def test_gone_task_cannot_be_closed(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            p.sel[B.PRIORITY] = 2  # "A task that was renamed"
            p.on_key("c")
            self.assertIsNone(p.prompt)
            self.assertEqual(p.flash[0], p.t["is_gone"])

    def test_without_git_it_only_writes(self):
        with SampleVault() as sv:
            p = self.panel(sv, repo=False)
            p.section = B.NEXT
            p.on_key("c")
            p.on_key("y")
            self.assertIn("- [x] Write the launch post", sv.read("projects/website.md"))
            self.assertEqual(p.flash[0], p.t["closed"])

    def test_push_waits_for_a_running_fetch(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            p.busy = "check"  # the periodic fetch is running
            p.on_key("c")
            p.on_key("y")
            self.assertEqual(p.repo.pushes, [])
            p._jobs.put(("check", True, RemoteState()))  # the fetch ends
            p._collect_jobs()
            self.assertEqual(p.repo.pushes, [["travel.md"]])
            self.assertEqual(p.repo.messages, ["Close task: Book flights"])  # kept while it waited

    def test_close_message_template_long_text_and_fallback(self):
        with SampleVault() as sv:
            sv.write("long.md", "- [ ] " + "word " * 30 + "end\n")
            p = self.panel(sv)
            long_task = task(sv, ("word " * 30 + "end").strip())
            msg = p._close_message(long_task)
            self.assertTrue(msg.startswith("Close task: word word"), msg)
            self.assertTrue(msg.endswith("…"), msg)
            self.assertLessEqual(len(msg), len("Close task: ") + 60)
            sv.cfg.close_message = "Done {task} {other}"  # other braces stay as written
            self.assertEqual(p._close_message(task(sv, "Book flights")), "Done Book flights {other}")
            sv.cfg.close_message = ""  # empty: the configured commit message
            self.assertEqual(p._close_message(task(sv, "Book flights")), sv.cfg.commit_message)

    def test_a_reorder_push_keeps_the_configured_message(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            p.on_key("J")  # move the first PRIORITY task down
            p.on_key("y")  # yes to the push question
            self.assertEqual(p.repo.messages, [None])  # Repo falls back to commit_message

    def test_a_pull_question_does_not_replace_the_close_question(self):
        with SampleVault() as sv:
            p = self.panel(sv)
            p.on_key("c")
            p._jobs.put(("check", True, RemoteState(behind=1, head="abc")))
            p._collect_jobs()
            self.assertEqual(p.prompt[0], "close")


class CloseMouseTests(unittest.TestCase):
    def test_click_on_the_box_asks_and_elsewhere_only_selects(self):
        with SampleVault() as sv:
            p = Panel(sv.cfg, today=TODAY)
            p.render(50, 40)
            row = row_of(p, ("item", B.TOMORROW, 0))
            p.on_mouse(Mouse("press", 0, 20, row))  # on the text
            p.on_mouse(Mouse("release", 0, 20, row))
            self.assertEqual(p.section, B.TOMORROW)
            self.assertIsNone(p.prompt)
            p.render(50, 40)
            row = row_of(p, ("item", B.TODAY, 0))
            p.on_mouse(Mouse("press", 0, 2, row))  # on the [ ]
            self.assertEqual(p.section, B.TODAY)  # the row it asks about is selected
            self.assertEqual((p.prompt[0], p.prompt[1].label), ("close", "Ship the pricing page"))
            self.assertIsNone(p.drag)
            p.on_mouse(Mouse("release", 0, 2, row))
            p.on_key("y")
            self.assertIn("- [x] Ship the pricing page", sv.read("projects/website.md"))

    def test_details_lines_and_gone_rows_have_no_box(self):
        with SampleVault() as sv:
            p = Panel(sv.cfg, today=TODAY)
            p.expanded = True  # details under PRIORITY 1
            p.render(50, 40)
            rows = sorted(r for r, h in p.hits.items() if h == ("item", B.PRIORITY, 0))
            self.assertGreater(len(rows), 1)
            p.on_mouse(Mouse("press", 0, 1, rows[1]))  # a details line
            self.assertIsNone(p.prompt)
            p.render(50, 40)
            p.on_mouse(Mouse("press", 0, 1, row_of(p, ("item", B.PRIORITY, 2))))  # gone
            self.assertIsNone(p.prompt)
            self.assertIsNotNone(p.drag)  # an ordinary press: it can still be dragged away

    def test_drag_from_the_text_still_works(self):
        with SampleVault() as sv:
            p = Panel(sv.cfg, today=TODAY)
            p.render(50, 40)
            src = row_of(p, ("item", B.TODAY, 0))
            p.on_mouse(Mouse("press", 0, 8, src))
            p.render(50, 40)
            p.on_mouse(Mouse("drag", 0, 8, src + 1))
            p.render(50, 40)
            dst = row_of(p, ("header", B.TOMORROW))
            p.on_mouse(Mouse("drag", 0, 1, dst))  # dragging and dropping in the box column is still a drop
            p.on_mouse(Mouse("release", 0, 1, dst))
            self.assertIsNone(p.prompt)
            self.assertIn("Ship the pricing page 📅 2030-01-16", sv.read("projects/website.md"))

    def test_click_on_a_search_result_box(self):
        with SampleVault() as sv:
            p = Panel(sv.cfg, today=TODAY)
            p.on_key("/")
            for ch in "piano":
                p.on_key(ch)
            p.render(50, 30)
            p.on_mouse(Mouse("press", 0, 2, row_of(p, ("result", 0))))
            self.assertEqual(p.prompt[1].label, "Learn the piano")
            p.on_key("y")
            self.assertIn("- [x] Learn the piano ✅ 2030-01-15", sv.read("todo.md"))
            self.assertEqual(p.search["results"], [])  # the search stays open, without it


@unittest.skipUnless(shutil.which("git"), "git not installed")
class CloseGitTests(unittest.TestCase):
    """End to end against a real local bare remote: the close is committed and pushed."""

    def test_close_commits_the_note_and_the_order_file_and_pushes(self):
        with SampleVault() as sv:
            remote = os.path.join(sv.tmp, "remote.git")
            subprocess.run(["git", "init", "-q", "--bare", "-b", "main", remote], check=True)
            subprocess.run(["git", "init", "-q", "-b", "main", sv.root], check=True)
            for k, v in (("user.name", "Test"), ("user.email", "test@example.com"), ("core.autocrlf", "false")):
                git(sv.root, "config", k, v)
            git(sv.root, "add", ".")
            git(sv.root, "commit", "-q", "-m", "init")
            git(sv.root, "remote", "add", "origin", remote)
            git(sv.root, "push", "-q", "-u", "origin", "main")
            sv.cfg.git_sync = True
            p = Panel(sv.cfg, today=TODAY)
            self.assertIsNotNone(p.repo)
            p.on_key("c")
            p.on_key("y")
            deadline = time.monotonic() + 60
            while p.busy and time.monotonic() < deadline:
                time.sleep(0.05)
                p._collect_jobs()
            self.assertEqual(p.flash[0], "pushed")
            self.assertEqual(git(remote, "log", "-1", "--format=%s", "main").strip(), "Close task: Book flights")
            self.assertEqual(sorted(git(remote, "show", "--name-only", "--format=", "main").split()),
                             ["task_priority.md", "travel.md"])
            self.assertIn("- [x] Book flights 📅 2030-01-12 ✅ 2030-01-15",
                          git(remote, "show", "main:travel.md"))
            self.assertEqual(git(sv.root, "status", "--porcelain"), "")
            self.assertFalse(p.dirty_file)


if __name__ == "__main__":
    unittest.main()
