"""Read open tasks from a folder of Markdown notes.

A task is a list item with an empty checkbox (`- [ ] text`, also `*`, `+` or `1.`),
outside fenced code blocks. A due date is the Obsidian Tasks marker `📅 YYYY-MM-DD`;
any other date in the text is just context. Files are re-parsed only when their
modification time changes, so rescanning a vault of a few thousand notes every
few seconds costs little more than one stat() per file.
"""

import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from datetime import date

TASK_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\[ \]\s+(.+?)\s*$")
CHECKBOX_RE = re.compile(r"^(\s*(?:[-*+]|\d+[.)])\s+)\[ \]")
BLOCK_ID_RE = re.compile(r"\s+\^[A-Za-z0-9-]+$")  # an Obsidian block link (`^abc123`) ends the line
DUE_RE = re.compile(r"\s*📅\s*(\d{4})-(\d{2})-(\d{2})")
LINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


@dataclass(frozen=True)
class Task:
    key: str          # identity: note name + normalized words (survives a new due date)
    text: str         # the task as written, without the due marker
    note: str         # note name (file name without .md): what a [[wikilink]] points to
    note_title: str   # first alias, else title, else the note name
    path: str         # path relative to the vault, with forward slashes
    line: int         # 1-based line number
    due: date = None
    in_now: bool = False

    @property
    def label(self):
        return clean(self.text)


def normalize(text):
    """Words of a task, lowercased, ignoring punctuation, link syntax and the due marker."""
    text = LINK_RE.sub(lambda m: m.group(1), DUE_RE.sub("", text))
    return " ".join(re.findall(r"\w+", text.lower()))


def task_key(note, text):
    return f"{note.lower()}::{normalize(text)}"


def clean(text):
    """Display text: [[links]] as their alias or name, no bold/italic stars or due marker."""
    text = LINK_RE.sub(lambda m: m.group(2) or m.group(1), DUE_RE.sub("", text))
    return re.sub(r"\s+", " ", text.replace("**", "").replace("__", "")).strip()


def has_prefix(text, prefixes):
    """True when the task's display text starts with one of `prefixes` (case-insensitive),
    or when there are none: an empty `only_prefixes` shows every task."""
    return not prefixes or clean(text).casefold().startswith(tuple(p.casefold() for p in prefixes))


def parse_due(text):
    m = DUE_RE.search(text)
    if not m:
        return None
    try:
        return date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None


def _unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def frontmatter_title(lines):
    """First alias, else title, from YAML frontmatter, without a YAML library: only
    `title: x`, `aliases: [a, b]` and a block list under `aliases:` are understood."""
    if not lines or lines[0].strip() != "---":
        return None
    title, aliases, in_aliases = None, [], False
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if in_aliases and re.match(r"^\s+-\s+", line):
            aliases.append(_unquote(re.sub(r"^\s+-\s+", "", line)))
            continue
        in_aliases = False
        if line.startswith("title:"):
            title = _unquote(line[6:]) or None
        elif line.startswith("aliases:"):
            rest = line[8:].strip()
            if rest.startswith("[") and rest.endswith("]"):
                aliases += [_unquote(a) for a in rest[1:-1].split(",") if a.strip()]
            elif not rest:
                in_aliases = True
    return (aliases[0] if aliases else None) or title


def parse_note(text, rel_path, now_heading=None):
    """Open tasks of one note. If `now_heading` is given, tasks under that heading
    (until the next heading of the same or a higher level) are marked in_now."""
    lines = text.splitlines()
    note = os.path.splitext(os.path.basename(rel_path))[0]
    title = frontmatter_title(lines) or note
    tasks, fenced, now_level = [], False, None
    for n, line in enumerate(lines, 1):
        if FENCE_RE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        h = HEADING_RE.match(line)
        if h:
            level = len(h.group(1))
            if now_level is not None and level <= now_level:
                now_level = None
            if now_heading and h.group(2).strip().lower() == now_heading.lower():
                now_level = level
            continue
        m = TASK_RE.match(line)
        if not m:
            continue
        raw = m.group(1)
        body = DUE_RE.sub("", raw).strip()
        if not body:
            continue
        tasks.append(Task(key=task_key(note, raw), text=body, note=note, note_title=title, path=rel_path,
                          line=n, due=parse_due(raw), in_now=now_level is not None))
    return tasks


def set_due(root, task, day, updated_field="updated"):
    """Give `task` the due date `day` in its own note: the date of its `📅` marker is
    replaced, or a marker is added at the end of the line. Nothing else in the file
    changes, except the frontmatter `updated_field` (set to today) when there is one.

    The task is looked up again by its key in the file as it is now; `task.line` is not
    trusted, because the note may have been edited since the last scan. Returns False,
    without writing, when the task is not there anymore."""
    path = os.path.join(root, task.path)
    with open(path, "rb") as f:
        text = f.read().decode("utf-8")
    current = next((t for t in parse_note(text, task.path) if t.key == task.key), None)
    if current is None:
        return False
    lines = text.splitlines(keepends=True)
    line = lines[current.line - 1]
    body = line.rstrip("\r\n")
    ending = line[len(body):]
    stamp = f"📅 {day.isoformat()}"
    if DUE_RE.search(body):
        body = re.sub(r"📅\s*\d{4}-\d{2}-\d{2}", stamp, body, count=1)
    else:
        body = f"{body.rstrip()} {stamp}"
    lines[current.line - 1] = body + ending
    if updated_field:
        _bump_updated(lines, updated_field)
    _write_atomic(path, "".join(lines))
    return True


def close_task(root, task, day, updated_field="updated"):
    """Mark `task` done in its own note the way Obsidian Tasks does: `- [ ] text` becomes
    `- [x] text ✅ YYYY-MM-DD` (the date is `day`), after any `📅` date and before a
    trailing `^block-id`. Nothing else in the file changes, except the frontmatter
    `updated_field` (set to today) when there is one.

    Stricter than set_due, because closing cannot be undone from the panel: the line must
    still read exactly as it did at the last scan (same words and due date; it may have
    moved). Returns False, without writing, when it does not."""
    path = os.path.join(root, task.path)
    with open(path, "rb") as f:
        text = f.read().decode("utf-8")
    same = [t for t in parse_note(text, task.path) if (t.key, t.text, t.due) == (task.key, task.text, task.due)]
    current = next((t for t in same if t.line == task.line), same[0] if same else None)
    if current is None:
        return False
    lines = text.splitlines(keepends=True)
    line = lines[current.line - 1]
    body = line.rstrip("\r\n")
    ending = line[len(body):]
    body = CHECKBOX_RE.sub(r"\1[x]", body.rstrip(), count=1)
    stamp = f" ✅ {day.isoformat()}"
    block = BLOCK_ID_RE.search(body)
    body = body[:block.start()] + stamp + body[block.start():] if block else body + stamp
    lines[current.line - 1] = body + ending
    if updated_field:
        _bump_updated(lines, updated_field)
    _write_atomic(path, "".join(lines))
    return True


def _bump_updated(lines, field):
    """Set `field:` in the frontmatter (if the note has it) to today, in place."""
    if not lines or lines[0].lstrip("﻿").rstrip("\r\n") != "---":
        return
    for i in range(1, len(lines)):
        stripped = lines[i].rstrip("\r\n")
        if stripped == "---":
            return
        if stripped.startswith(f"{field}:"):
            lines[i] = f"{field}: {date.today().isoformat()}" + lines[i][len(stripped):]
            return


def _write_atomic(path, text):
    """Write through a temporary file in the same folder, so a crash never leaves half a note."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", prefix=".htasks-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("utf-8"))
        shutil.copymode(path, tmp)  # mkstemp makes 0600 files; keep the note's own mode
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


class Vault:
    """The open tasks of a vault (only those with `only_prefixes`, if set), re-read incrementally."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.root = cfg.vault
        self._cache = {}  # rel path -> (mtime_ns, size, tasks)
        self.tasks = []
        self.error = None

    def _skipped(self, rel):
        rel = rel.lower()
        return any(rel == p.lower().strip("/") or rel.startswith(p.lower().strip("/") + "/")
                   for p in self.cfg.skip_paths)

    def _files(self):
        skip = set(self.cfg.skip_dirs)
        order_rel = self.cfg.order_file.replace("\\", "/")
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = sorted(d for d in dirnames if d not in skip)
            for name in sorted(filenames):
                if not name.endswith(".md"):
                    continue
                full = os.path.join(dirpath, name)
                rel = os.path.relpath(full, self.root).replace("\\", "/")
                if rel != order_rel and not self._skipped(rel):
                    yield full, rel

    def forget(self, rel):
        """Make the next scan re-read `rel`. Needed after the panel writes a note itself: two
        quick edits can leave the same size and, on Windows, the same mtime, so the stamp alone
        would miss the second one."""
        self._cache.pop(rel.replace("\\", "/"), None)

    def scan(self):
        """Refresh `self.tasks`. Returns True when anything changed."""
        if not self.root or not os.path.isdir(self.root):
            self.error = "vault not found"
            self.tasks = []
            return True
        self.error = None
        now_rel = self.cfg.now_note.replace("\\", "/")
        seen, changed = set(), False
        for full, rel in self._files():
            seen.add(rel)
            try:
                st = os.stat(full)
            except OSError:
                continue
            stamp = (st.st_mtime_ns, st.st_size)
            cached = self._cache.get(rel)
            if cached and cached[0] == stamp:
                continue
            try:
                with open(full, encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError:
                continue
            heading = self.cfg.now_heading if rel == now_rel else None
            self._cache[rel] = (stamp, parse_note(text, rel, heading))
            changed = True
        for rel in set(self._cache) - seen:
            del self._cache[rel]
            changed = True
        if changed or not self.tasks:
            self.tasks = [t for rel in sorted(self._cache) for t in self._cache[rel][1]
                          if has_prefix(t.text, self.cfg.only_prefixes)]
        return changed
