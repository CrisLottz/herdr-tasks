"""Git sync against a real bare remote and two clones (no network)."""

import os
import shutil
import subprocess
import tempfile
import unittest

from htasks.gitsync import GitError, Repo

ORDER = "task_priority.md"


def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, check=True).stdout


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


@unittest.skipUnless(shutil.which("git"), "git not installed")
class GitSyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="htasks-git-")
        self.remote = os.path.join(self.tmp, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.remote], check=True)
        self.a = self._clone("a")
        write(os.path.join(self.a, ORDER), "<!-- herdr-tasks:start -->\n1. [[x]] — One\n<!-- herdr-tasks:end -->\n")
        write(os.path.join(self.a, "note.md"), "- [ ] One\n")
        write(os.path.join(self.a, "other.md"), "- [ ] Other\n")
        git(self.a, "add", ".")
        git(self.a, "commit", "-q", "-m", "init")
        git(self.a, "push", "-q", "-u", "origin", "main")
        self.b = self._clone("b")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _clone(self, name):
        path = os.path.join(self.tmp, name)
        subprocess.run(["git", "clone", "-q", "-c", "core.autocrlf=false", self.remote, path], check=True,
                       capture_output=True)
        for k, v in (("user.name", "Test"), ("user.email", "test@example.com")):
            git(path, "config", k, v)
        return path

    def test_commit_push_commits_only_the_order_file(self):
        write(os.path.join(self.a, ORDER), "<!-- herdr-tasks:start -->\n<!-- herdr-tasks:end -->\n")
        write(os.path.join(self.a, "note.md"), "- [ ] One\n- [ ] Two\n")
        git(self.a, "add", "note.md")  # something else staged: must stay staged, uncommitted
        repo = Repo(self.a, ORDER, "Reorder task priority")
        self.assertTrue(repo.file_dirty())
        self.assertEqual(repo.commit_push(), "pushed")
        self.assertFalse(repo.file_dirty())
        self.assertEqual(git(self.a, "show", "--name-only", "--format=%s", "HEAD").split(),
                         ["Reorder", "task", "priority", ORDER])
        self.assertIn("M  note.md", git(self.a, "status", "--porcelain"))
        self.assertEqual(git(self.a, "rev-parse", "HEAD"), git(self.remote, "rev-parse", "main"))

    def test_commit_push_also_commits_the_redated_notes(self):
        os.makedirs(os.path.join(self.a, "días"))
        accented = "días/café.md"  # git quotes such names unless read with -z
        write(os.path.join(self.a, accented), "- [ ] Coffee 📅 2030-01-15\n")
        write(os.path.join(self.a, "note.md"), "- [ ] One 📅 2030-01-16\n")
        write(os.path.join(self.a, "other.md"), "- [ ] Other, edited by hand\n")  # not ours: stays out
        repo = Repo(self.a, ORDER, "tasks")
        self.assertEqual(repo.dirty_files(["note.md", accented]), [accented, "note.md"])
        self.assertEqual(repo.commit_push(["note.md", accented]), "pushed")
        self.assertEqual(repo.dirty_files(["note.md", accented]), [])
        self.assertEqual(git(self.a, "status", "--porcelain").split(), ["M", "other.md"])
        self.assertEqual(git(self.a, "rev-parse", "HEAD"), git(self.remote, "rev-parse", "main"))

    def test_check_sees_remote_order_change_and_pull_brings_it(self):
        write(os.path.join(self.a, ORDER), "<!-- herdr-tasks:start -->\n<!-- herdr-tasks:end -->\n")
        Repo(self.a, ORDER, "m").commit_push()
        b = Repo(self.b, ORDER, "m")
        state = b.check()
        self.assertEqual((state.behind, state.ahead, state.order_changed), (1, 0, True))
        self.assertEqual(b.pull(), "pulled 1 commit(s)")
        self.assertEqual(b.check().behind, 0)
        self.assertEqual(b.pull(), "already up to date")

    def test_check_other_file_changed(self):
        write(os.path.join(self.a, "note.md"), "- [ ] changed\n")
        git(self.a, "commit", "-q", "-am", "note")
        git(self.a, "push", "-q")
        state = Repo(self.b, ORDER, "m").check()
        self.assertEqual((state.behind, state.order_changed), (1, False))

    def test_push_rebases_over_remote_work(self):
        write(os.path.join(self.a, "note.md"), "- [ ] from a\n")
        git(self.a, "commit", "-q", "-am", "a")
        git(self.a, "push", "-q")
        write(os.path.join(self.b, ORDER), "<!-- herdr-tasks:start -->\n1. [[x]] — Two\n<!-- herdr-tasks:end -->\n")
        write(os.path.join(self.b, "scratch.md"), "untracked edit\n")
        git(self.b, "mv", "other.md", "renamed.md")  # a staged rename, like a vault hook makes
        self.assertEqual(Repo(self.b, ORDER, "m").commit_push(), "pushed")
        self.assertTrue(os.path.exists(os.path.join(self.b, "scratch.md")))  # left alone
        status = git(self.b, "status", "--porcelain")
        self.assertIn("R  other.md -> renamed.md", status)  # still staged as a rename
        self.assertEqual(read(os.path.join(self.b, "note.md")), "- [ ] from a\n")
        log = git(self.remote, "log", "--format=%s", "main").split()
        self.assertEqual(log, ["m", "a", "init"])

    def test_conflict_aborts_and_leaves_no_rebase(self):
        for clone, text in ((self.a, "A"), (self.b, "B")):
            write(os.path.join(clone, ORDER), f"<!-- herdr-tasks:start -->\n1. [[x]] — {text}\n<!-- herdr-tasks:end -->\n")
        Repo(self.a, ORDER, "m").commit_push()
        b = Repo(self.b, ORDER, "m")
        with self.assertRaises(GitError):
            b.commit_push()
        self.assertFalse(b._rebase_in_progress())
        self.assertIn("— B", read(os.path.join(self.b, ORDER)))

    def test_no_upstream(self):
        lone = os.path.join(self.tmp, "lone")
        subprocess.run(["git", "init", "-q", lone], check=True)
        for k, v in (("user.name", "Test"), ("user.email", "test@example.com")):
            git(lone, "config", k, v)
        write(os.path.join(lone, ORDER), "x\n")
        repo = Repo(lone, ORDER, "m")
        self.assertEqual(repo.commit_push(), "committed (no upstream to push to)")
        self.assertFalse(repo.check().upstream)


if __name__ == "__main__":
    unittest.main()
