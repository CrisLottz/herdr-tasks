"""Git sync for the order file. The panel only calls these after you said yes.

- commit_push(): commits the order file, plus the notes whose due dates the panel
  changed, and nothing else (`git commit -- <files>` leaves anything else you had
  staged alone), then, only if the remote moved, rebases on it, and pushes.
- check(): `git fetch` and counts how far the remote is ahead. Fetch never touches
  your files.
- pull(): fetch, then rebase on the remote if it moved.

Rebasing needs a clean tree, so other uncommitted edits are stashed first and
restored with `git stash pop --index`, which also restores what was staged (a
plain --autostash would unstage it, and a staged `git mv` would come back as a
delete plus an untracked file). When a rebase stops on a conflict it is aborted
at once, so the repository is never left half-rebased; the panel shows the
message and you resolve it yourself. Hooks are never skipped.
"""

import os
import subprocess
from dataclasses import dataclass


class GitError(RuntimeError):
    pass


@dataclass
class RemoteState:
    behind: int = 0          # commits on the remote you don't have
    ahead: int = 0           # local commits not pushed
    order_changed: bool = False  # the remote changed the order file
    head: str = ""           # remote commit id, to ask only once per remote change
    upstream: bool = True


class Repo:
    def __init__(self, vault, rel_file, message):
        self.vault = vault
        self.rel_file = rel_file.replace("\\", "/")
        self.message = message

    def git(self, *args, timeout=60, check=True):
        try:
            out = subprocess.run(["git", "-C", self.vault, *args], capture_output=True, text=True,
                                 encoding="utf-8", errors="replace", timeout=timeout,
                                 env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        except (OSError, subprocess.SubprocessError) as exc:
            raise GitError(str(exc)) from exc
        if check and out.returncode != 0:
            raise GitError(last_line(out.stderr or out.stdout) or f"git {args[0]} failed")
        return out

    def is_repo(self):
        try:
            return self.git("rev-parse", "--is-inside-work-tree", check=False).stdout.strip() == "true"
        except GitError:
            return False

    def has_upstream(self):
        return self.git("rev-parse", "--abbrev-ref", "@{u}", check=False).returncode == 0

    def _files(self, extra=()):
        return [self.rel_file] + sorted({p.replace("\\", "/") for p in extra} - {self.rel_file})

    def dirty_files(self, extra=()):
        """Which of the order file and `extra` (notes the panel edited) differ from the last commit."""
        files = self._files(extra)
        # -z: paths come unquoted (no \303\251 escapes for accented names); a rename is
        # "R  new\0old\0", so the entry after an R or C is skipped.
        out = self.git("status", "--porcelain", "-z", "--untracked-files=all", "--", *files, check=False)
        dirty, parts, i = set(), out.stdout.split("\0"), 0
        while i < len(parts):
            entry = parts[i]
            if len(entry) > 3:
                dirty.add(entry[3:])
                i += 1 if entry[0] not in "RC" else 2
            else:
                i += 1
        return [f for f in files if f in dirty]

    def file_dirty(self, extra=()):
        """True if the order file (or one of `extra`) differs from the last commit (or is new)."""
        return bool(self.dirty_files(extra))

    def _rebase_in_progress(self):
        git_dir = self.git("rev-parse", "--git-dir").stdout.strip()
        git_dir = git_dir if os.path.isabs(git_dir) else os.path.join(self.vault, git_dir)
        return any(os.path.exists(os.path.join(git_dir, d)) for d in ("rebase-merge", "rebase-apply"))

    def _behind(self):
        return int(self.git("rev-list", "--count", "HEAD..@{u}").stdout.strip() or 0)

    def _rebase_on_upstream(self):
        """Fetch; if the remote moved, rebase on it keeping local edits (see the
        module docstring). Returns the number of commits brought in."""
        self.git("fetch", "--quiet", timeout=120)
        behind = self._behind()
        if not behind:
            return 0
        local = self.git("status", "--porcelain", "--untracked-files=no").stdout.strip()
        stashed = False
        if local:
            self.git("stash", "push", "--quiet", "-m", "herdr-tasks: local edits during sync")
            stashed = True
        out = self.git("rebase", "@{u}", timeout=120, check=False)
        failed = out.returncode != 0
        if failed and self._rebase_in_progress():
            self.git("rebase", "--abort", check=False)
        if stashed:
            pop = self.git("stash", "pop", "--index", "--quiet", check=False)
            if pop.returncode != 0:
                raise GitError("synced, but your local edits did not apply cleanly: they are kept "
                               "in `git stash list`")
        if failed:
            raise GitError("rebase failed, nothing was changed: " + (last_line(out.stderr or out.stdout) or "?"))
        return behind

    def commit_push(self, extra=(), message=None):
        """Commit the order file and the notes in `extra` that changed, rebase on the remote
        if it moved, push. `message` replaces the configured commit message for this commit
        (a closed task names itself). Returns a short message for the panel."""
        committed = False
        dirty = self.dirty_files(extra)
        if dirty:
            self.git("add", "--", *dirty)
            self.git("commit", "-m", message or self.message, "--", *dirty)
            committed = True
        if not self.has_upstream():
            return "committed (no upstream to push to)" if committed else "nothing to commit"
        self._rebase_on_upstream()
        ahead = int(self.git("rev-list", "--count", "@{u}..HEAD").stdout.strip() or 0)
        if ahead:
            self.git("push", timeout=120)
            return "pushed"
        return "already up to date"

    def check(self):
        """Fetch and compare with the upstream branch."""
        if not self.has_upstream():
            return RemoteState(upstream=False)
        self.git("fetch", "--quiet", timeout=60)
        counts = self.git("rev-list", "--left-right", "--count", "HEAD...@{u}").stdout.split()
        ahead, behind = (int(counts[0]), int(counts[1])) if len(counts) == 2 else (0, 0)
        changed = False
        if behind:
            files = self.git("diff", "--name-only", "HEAD...@{u}", "--", self.rel_file).stdout
            changed = bool(files.strip())
        head = self.git("rev-parse", "@{u}").stdout.strip()
        return RemoteState(behind=behind, ahead=ahead, order_changed=changed, head=head)

    def pull(self):
        n = self._rebase_on_upstream()
        return f"pulled {n} commit(s)" if n else "already up to date"


def last_line(text):
    lines = [l.strip() for l in (text or "").strip().splitlines() if l.strip()]
    return lines[-1][:160] if lines else ""
