"""The priority list, saved as a plain Markdown note inside the vault.

The list lives between two HTML comments (hidden in Obsidian's reading view), one
task per line, so git merges edits from different machines line by line and you
can also reorder it by hand in any editor:

    <!-- herdr-tasks:start -->
    1. [[website]] — Ship the pricing page
    2. [[todo]] — Renew passport
    <!-- herdr-tasks:end -->

Everything outside the markers (frontmatter, headings, notes) is kept as is. A
line is matched to a task by note name + words (see vault.task_key), so a task
keeps its place when its due date changes, but not when its words change.
"""

import os
import re
import tempfile
from dataclasses import dataclass
from datetime import date

from .vault import task_key

START, END = "<!-- herdr-tasks:start -->", "<!-- herdr-tasks:end -->"
ENTRY_RE = re.compile(r"^\s*\d+[.)]\s+\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]\s+[—–-]+\s+(.+?)\s*$")
NEW_FILE = "# Task priority\n\nOrdered by herdr-tasks. You can also move these lines by hand.\n\n"


@dataclass(frozen=True)
class Entry:
    note: str
    text: str

    @property
    def key(self):
        return task_key(self.note, self.text)

    @classmethod
    def of(cls, task):
        return cls(task.note, task.text)


def merge_hidden(full, old, new):
    """The whole list to save when the panel shows only part of it (`only_prefixes`).

    `full` is the list in the file, `old` the part that was shown and `new` that part after
    an edit. Entries that were not shown keep their places. Reordered ones swap among the
    places the shown ones had; an added one goes right before the shown entry that follows
    it, or to the end of the list."""
    old_keys, new_keys = {e.key for e in old}, {e.key for e in new}
    kept = iter([e for e in new if e.key in old_keys])
    out = []
    for e in full:
        if e.key not in old_keys:
            if e.key not in new_keys:
                out.append(e)
        elif e.key in new_keys:
            out.append(next(kept))
    after = None  # the shown entry that follows the one being added
    for e in reversed(new):
        if e.key not in old_keys:
            out.insert(len(out) if after is None else out.index(after), e)
        after = e
    return out


class OrderFile:
    def __init__(self, path, updated_field="updated"):
        self.path = path
        self.updated_field = updated_field
        self.entries = []
        self._head, self._tail, self._nl = NEW_FILE, "", "\n"
        self._stamp = None
        self.error = None

    # --- reading -----------------------------------------------------------------
    def _disk_stamp(self):
        try:
            st = os.stat(self.path)
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def changed_on_disk(self):
        return self._disk_stamp() != self._stamp

    def load(self):
        """Read the file (a missing file is an empty list). Returns True if the
        entries changed."""
        self._stamp = self._disk_stamp()
        try:
            with open(self.path, encoding="utf-8", newline="") as f:
                text = f.read()
        except FileNotFoundError:
            changed = bool(self.entries)
            self.entries, self._head, self._tail, self.error = [], NEW_FILE, "", None
            return changed
        except OSError as exc:
            self.error = str(exc)
            return False
        self.error = None
        self._nl = "\r\n" if "\r\n" in text else "\n"
        text = text.replace("\r\n", "\n")
        if START in text and END in text.split(START, 1)[1]:
            self._head, rest = text.split(START, 1)
            body, self._tail = rest.split(END, 1)
        else:
            self._head, body, self._tail = text if text.endswith("\n") or not text else text + "\n", "", ""
        entries = [Entry(m.group(1).strip(), m.group(2)) for m in map(ENTRY_RE.match, body.split("\n")) if m]
        changed = entries != self.entries
        self.entries = entries
        return changed

    # --- writing -----------------------------------------------------------------
    def _bump_updated(self, head):
        if not self.updated_field or not head.startswith("---\n"):
            return head
        end = head.find("\n---", 3)
        if end < 0:
            return head
        front = re.sub(rf"(?m)^{re.escape(self.updated_field)}:.*$",
                       f"{self.updated_field}: {date.today().isoformat()}", head[:end])
        return front + head[end:]

    def compose(self, entries, head=None):
        """The whole file for `entries`: kept header, the marked list, kept tail."""
        head = self._head if head is None else head
        if head and not head.endswith("\n"):
            head += "\n"
        lines = [f"{i}. [[{e.note}]] — {e.text}" for i, e in enumerate(entries, 1)]
        return head + "\n".join([START, *lines, END]) + (self._tail or "\n")

    def save(self, entries):
        """Write the list (atomically: temp file + rename). Returns True if the file changed."""
        entries = list(entries)
        head = self._bump_updated(self._head)
        text = self.compose(entries, head)
        try:
            with open(self.path, encoding="utf-8", newline="") as f:
                current = f.read().replace("\r\n", "\n")
        except OSError:
            current = None
        if current is not None and self._strip_updated(current) == self._strip_updated(text):
            self.entries = entries
            return False
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.path) or ".", prefix=".htasks-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text.replace("\n", self._nl))
        os.replace(tmp, self.path)
        self._head, self.entries = head, entries
        self._stamp = self._disk_stamp()
        return True

    def _strip_updated(self, text):
        if not self.updated_field:
            return text
        return re.sub(rf"(?m)^{re.escape(self.updated_field)}:.*$", "", text)
