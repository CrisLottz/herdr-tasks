"""The task panel: sections, keyboard, mouse and git prompts.

Data flow:
    Vault.scan() ──► tasks ─┐
                            ├─► board.build() ──► render()
    OrderFile.load() ► entries ┘
Every edit goes through _save(): it writes the order file right away (so nothing
is lost if the panel closes) and, when git sync is on, shows the commit & push
question. Moving a task to TODAY or TOMORROW (drag, or `<` `>`) rewrites the `📅`
date on its line in its own note (vault.set_due); those notes join the next commit.
Closing a task (`c`, or a click on its `[ ]`) asks once, marks its line done
(vault.close_task), unpins it, and commits & pushes without a second question.
Git runs on a worker thread so the panel never freezes; results come back through
a queue read in update().
"""

import os
import queue
import threading
import time
import webbrowser
from datetime import date, timedelta
from urllib.parse import quote

from . import board as B
from .gitsync import GitError, Repo
from .i18n import strings
from .order import Entry, OrderFile, merge_hidden
from .term import Mouse
from .ui import (BOLD, CYAN, DIM, GREEN, GREY, MAGENTA, RED, RESET, REVERSE, SPINNER, YELLOW, fit, lr,
                 pad, width, wrap)
from .vault import Vault, close_task, has_prefix, set_due

SCAN_EVERY = 2.0        # seconds between vault rescans (only changed files are re-read)
DOUBLE_CLICK = 0.45     # seconds
UNFOCUSED_ROWS = {B.PRIORITY: 8}  # rows an unfocused section may take; others get 3
DETAIL_LINES = 6
DROP_TO = (B.PRIORITY, B.TODAY, B.TOMORROW)  # NEXT and MONTH have no single day; nothing is moved into OVERDUE
CHECKBOX = "[ ]"        # plain ASCII: always 3 cells, whatever the font
CHECK_COLS = 4          # a press in screen columns 0-3 of a task row (margin + "[ ]") closes it


class Panel:
    def __init__(self, cfg, today=None):
        self.cfg = cfg
        self.t = strings(cfg.lang)
        self.vault = Vault(cfg)
        self.order = OrderFile(cfg.order_path, cfg.updated_field) if cfg.vault else None
        self.repo = None
        if cfg.vault and cfg.git_sync and os.path.isdir(cfg.vault):
            repo = Repo(cfg.vault, cfg.order_file, cfg.commit_message)
            self.repo = repo if repo.is_repo() else None
        self._today_override = today
        self.entries, self.board = [], B.Board()
        self.section, self.sel = B.PRIORITY, [0] * len(B.SECTION_IDS)
        self.expanded = False
        self.hidden = cfg.start_hidden
        self.show_stale = False      # v: list the tasks overdue for more than stale_days inside OVERDUE
        self.help = False
        self.search = None           # {"query": str, "results": [Task], "sel": int}
        self.prompt = None           # ("push" | "pull", text) or ("close", vault.Task)
        self.flash = ("", 0.0)
        self.tick = 0
        self.dirty_file = False      # order file (or a note we re-dated) differs from the last commit
        self.touched = set()         # notes the panel edited (due dates, closed tasks), for the next commit
        self.remote = None           # gitsync.RemoteState
        self.asked_head = ""         # remote head we already asked about
        self.busy = None             # name of the running git job
        self._push_waiting = False   # a push asked for while another git job ran; starts after it
        self._pushing = set()        # the notes the running push commits
        self._push_message = None    # commit message for the next push (a close), else the configured one
        self._jobs = queue.Queue()
        self._next_scan = 0.0
        self._next_fetch = time.monotonic() + 3  # first fetch shortly after start
        self.drag = None             # {"key", "task", "from", "index", "row", "active", "target"}
        self.hits = {}               # screen row -> ("item", section, index) | ("header", section) | ...
        self.check_rows = set()      # screen rows that draw a task's [ ] box
        self._last_click = (0.0, -1)
        self._loaded_today = self.today
        self.reload(force=True)

    # --- data ----------------------------------------------------------------------
    @property
    def today(self):
        return self._today_override or date.today()

    def _say(self, msg):
        self.flash = (msg, time.monotonic() + 3)

    def _sections_shown(self):
        """Sections in the order of `cfg.sections`; PRIORITY is always there (pins need a place)."""
        ids = []
        for name in self.cfg.sections or B.SECTION_IDS:
            if name in B.SECTION_IDS and B.SECTION_IDS.index(name) not in ids:
                ids.append(B.SECTION_IDS.index(name))
        if B.PRIORITY not in ids:
            ids.insert(0, B.PRIORITY)
        if not self.cfg.now_note and B.NOW in ids:
            ids.remove(B.NOW)
        return ids

    def items(self, section):
        """The items of a section as shown. With `v`, OVERDUE also lists the old ones, first, so
        the whole section reads oldest to newest."""
        if section == B.OVERDUE and self.show_stale:
            return self.board.stale_items + self.board.sections[section]
        return self.board.sections[section]

    def toggle_stale(self):
        if not self.board.stale and not self.show_stale:
            return
        self.show_stale = not self.show_stale
        if self.show_stale:
            self.section, self.sel[B.OVERDUE] = B.OVERDUE, 0
        else:
            self.sel[B.OVERDUE] = max(0, min(self.sel[B.OVERDUE] - self.board.stale,
                                             len(self.items(B.OVERDUE)) - 1))

    def reload(self, force=False):
        """Rescan the vault and the order file; rebuild the board if anything moved."""
        changed = self.vault.scan()
        if self.order and (force or self.order.changed_on_disk()):
            changed |= self.order.load() or force
            # With only_prefixes, pins without the prefix belong to other machines: not shown (they
            # would look gone here) and put back in their places by _save.
            self.entries = [e for e in _dedupe(self.order.entries) if has_prefix(e.text, self.cfg.only_prefixes)]
            if self.repo:
                self._refresh_dirty()
        if changed or force or self._loaded_today != self.today:
            self._loaded_today = self.today
            self._rebuild()

    def _rebuild(self):
        self.board = B.build(self.vault.tasks, self.entries, self.today, self.cfg.window_days,
                             self.cfg.stale_days)
        for i in range(len(self.sel)):
            self.sel[i] = max(0, min(self.sel[i], len(self.items(i)) - 1))
        if self.search is not None:
            self._run_search()

    def _refresh_dirty(self):
        try:
            self.dirty_file = self.repo.file_dirty(self.touched)
        except GitError:
            self.dirty_file = False

    def update(self):
        self.tick += 1
        now = time.monotonic()
        if now >= self._next_scan:
            self._next_scan = now + SCAN_EVERY
            self.reload()
        self._collect_jobs()
        if self.repo and not self.busy and now >= self._next_fetch:
            self._next_fetch = now + max(0.5, float(self.cfg.fetch_minutes)) * 60
            self._start("check", self.repo.check)

    # --- git jobs ------------------------------------------------------------------
    def _start(self, name, fn):
        if self.busy:
            return
        self.busy = name

        def work():
            try:
                self._jobs.put((name, True, fn()))
            except GitError as exc:
                self._jobs.put((name, False, str(exc)))
            except Exception as exc:  # never let a worker kill the panel silently
                self._jobs.put((name, False, f"{type(exc).__name__}: {exc}"))

        threading.Thread(target=work, daemon=True).start()

    def _collect_jobs(self):
        while True:
            try:
                name, ok, result = self._jobs.get_nowait()
            except queue.Empty:
                if self._push_waiting and not self.busy:
                    self._push_waiting = False
                    self._push()
                return
            self.busy = None
            if not ok:
                self._say(f"git: {result}")
                if name != "check":
                    self.reload(force=True)
                continue
            if name == "check":
                self.remote = result
                self._refresh_dirty()  # a commit made outside the panel (a hook, Obsidian Git) clears ●
                if (result.behind and result.head != self.asked_head
                        and (self.prompt is None or self.prompt[0] not in ("push", "close"))):
                    self.asked_head = result.head
                    extra = self.t["ask_pull_extra"] if result.order_changed else ""
                    self.prompt = ("pull", self.t["ask_pull"].format(n=result.behind, extra=extra))
            else:
                self._say(result)
                self.remote = None
                if name == "push":
                    # Committed. Later edits to those notes are not ours to commit; notes edited
                    # while this push ran were not in it and stay for the next one.
                    self.touched -= self._pushing
                self.reload(force=True)
                self._next_fetch = time.monotonic() + 2  # refresh the ahead/behind counts

    def answer(self, yes):
        if not self.prompt:
            return
        kind, what = self.prompt
        self.prompt = None
        if kind == "push":
            if yes:
                self._push()
            else:
                self._say(self.t["kept"])
        elif kind == "pull":
            if yes:
                self._start("pull", self.repo.pull)
            else:
                self._say(self.t["skipped_pull"])
        elif kind == "close":
            if yes:
                self.close(what)
            else:
                self._say(self.t["not_closed"])

    def sync_now(self):
        if self.repo:
            if self.prompt and self.prompt[0] != "close":  # s answers push / pull, not a close
                self.prompt = None
            self._push()

    def _push(self, message=None):
        """Commit & push the order file and the notes the panel edited, with `message` if given
        (a close) or the configured one. If another git job is running (the periodic fetch),
        the push starts when it ends instead of being dropped, and keeps its message."""
        if message:
            self._push_message = message
        if self.busy:
            self._push_waiting = True
            return
        extra = tuple(self.touched)  # read now, not from the worker thread
        message, self._push_message = self._push_message, None
        self._pushing = set(extra)
        self._start("push", lambda: self.repo.commit_push(extra, message))

    # --- edits ---------------------------------------------------------------------
    def _save(self, entries, msg, select=None, wrote=False, push=False, message=None):
        """Every edit ends here. `entries` is the new priority list (None: unchanged); `wrote`
        means the panel edited a note (a new due date, a closed task). Saves, rescans, offers
        commit & push (or, with `push`, starts it without asking, committing with `message`),
        rebuilds, and puts the cursor on `select`: a PRIORITY index, or a task key to find in
        any section."""
        changed = wrote
        if entries is not None:
            entries = _dedupe(entries)
            full = merge_hidden(_dedupe(self.order.entries), self.entries, entries)
            self.entries = entries
            changed = self.order.save(full) or changed
        if wrote:
            self.vault.scan()
        if changed and self.repo:
            self._refresh_dirty()
            if self.dirty_file and push:
                self._push(message)
            elif self.dirty_file:
                self.prompt = ("push", self.t["ask_push"])
        self._rebuild()
        if isinstance(select, int):
            self.section, self.sel[B.PRIORITY] = B.PRIORITY, max(0, min(select, len(self.entries) - 1))
        elif isinstance(select, str):
            self._select_key(select)
        self._say(msg)

    def _select_key(self, key):
        for s in self._sections_shown():
            for i, it in enumerate(self.items(s)):
                if it.key == key:
                    self.section, self.sel[s] = s, i
                    return

    def _pinned(self, key):
        return any(e.key == key for e in self.entries)

    def _day_name(self, day):
        if day == self.today:
            return self.t["today"]
        if day == self.today + timedelta(days=1):
            return self.t["tomorrow"]
        return day.strftime("%d/%m")

    def _write_due(self, task, day):
        """Give `task` the due date `day` in its own note. False (with a message) if it failed."""
        return self._write_note(task, set_due, day)

    def _write_note(self, task, write, day):
        """Edit `task`'s line in its own note with `write` (vault.set_due or vault.close_task).
        False (with a message, after a rescan) if the line changed since the scan or it failed."""
        try:
            ok = write(self.cfg.vault, task, day, self.cfg.updated_field)
        except (OSError, UnicodeError) as exc:
            self._say(str(exc))
            return False
        self.vault.forget(task.path)  # the next scan re-reads it even if its stamp didn't move
        if not ok:
            self._say(self.t["changed_elsewhere"])
            self.reload(force=True)
            return False
        self.touched.add(task.path)
        return True

    def ask_close(self, obj):
        """`c`, or a click on a row's [ ]: ask once before closing the task (see close)."""
        if obj is None:
            return
        task = self._task_of(obj)
        if task is None:
            self._say(self.t["is_gone"])
            return
        self.prompt = ("close", task)

    def close(self, task):
        """Mark `task` done in its note (`- [x] … ✅ today`), take it out of PRIORITY if it is
        pinned, and commit & push at once: the close question already covered that."""
        if not self._write_note(task, close_task, self.today):
            return
        entries = [e for e in self.entries if e.key != task.key] if self._pinned(task.key) else None
        self._save(entries, self.t["closed"], wrote=True, push=True, message=self._close_message(task))

    def _close_message(self, task):
        """The commit message for closing `task`: `close_message` with {task} replaced by the
        task's text (cut to 60 characters). A plain replace, so other braces stay as written."""
        text = task.label
        if len(text) > 60:
            text = text[:59].rstrip() + "…"
        template = self.cfg.close_message or self.cfg.commit_message
        return template.replace("{task}", text)

    def pin(self, task, index=None, follow=False):
        """Put `task` in PRIORITY at `index` (default: last). With `priority_is_today` it also
        gets today's due date, since PRIORITY then means "today, before anything else"."""
        if task is None or self.order is None:
            return
        if self._pinned(task.key):
            self._say(self.t["already"])
            return
        wrote = self.cfg.priority_is_today and task.due != self.today
        if wrote and not self._write_due(task, self.today):
            return
        index = len(self.entries) if index is None else max(0, min(index, len(self.entries)))
        entries = list(self.entries)
        entries.insert(index, Entry.of(task))
        select = index if follow or self.section == B.PRIORITY else None
        self._save(entries, self.t["pinned"], select=select, wrote=wrote)

    def send(self, item, dest, index=None):
        """What a drop does: into PRIORITY the task is pinned at `index`; into TODAY or
        TOMORROW it gets that due date in its note and, if it was pinned, leaves PRIORITY."""
        if item is None:
            return
        if item.task is None:
            self._say(self.t["is_gone"])
            return
        if dest == B.PRIORITY:
            self.pin(item.task, index, follow=True)
            return
        day = self.today if dest == B.TODAY else self.today + timedelta(days=1)
        self._set_day(item, day, unpin=True)

    def shift_day(self, item, step):
        """`>` gives the task the day after its date (overdue or undated: tomorrow); `<` the day
        before, never earlier than today (overdue: today)."""
        if item is None:
            return
        task = item.task
        if task is None:
            self._say(self.t["is_gone"])
            return
        due = task.due or self.today
        if step > 0:
            day = max(due, self.today) + timedelta(days=1)
        else:
            day = max(self.today, due - timedelta(days=1)) if due > self.today else self.today
        # With priority_is_today a pinned task means "today": another day takes it out of PRIORITY.
        self._set_day(item, day, unpin=self.cfg.priority_is_today and day != self.today)

    def _set_day(self, item, day, unpin):
        task = item.task
        pinned = self._pinned(item.key)
        wrote = task.due != day
        entries = [e for e in self.entries if e.key != item.key] if unpin and pinned else None
        if not wrote and entries is None:
            return  # already there
        if wrote and not self._write_due(task, day):
            return
        self._save(entries, self.t["to_day"].format(day=self._day_name(day)), select=item.key, wrote=wrote)

    def unpin(self, index):
        if 0 <= index < len(self.entries):
            entries = list(self.entries)
            entries.pop(index)
            self._save(entries, self.t["unpinned"])

    def move(self, src, dst):
        """Move priority item `src` so that it ends at index `dst`."""
        n = len(self.entries)
        if not (0 <= src < n):
            return
        dst = max(0, min(dst, n - 1))
        if src == dst:
            return
        entries = list(self.entries)
        entries.insert(dst, entries.pop(src))
        self._save(entries, self.t["moved"], select=dst)

    def remove_gone(self):
        gone = {it.key for it in self.items(B.PRIORITY) if it.gone}
        if gone:
            self._save([e for e in self.entries if e.key not in gone],
                       self.t["removed_gone"].format(n=len(gone)))

    # --- selection helpers ---------------------------------------------------------
    def selected(self):
        if self.search is not None:
            res = self.search["results"]
            return res[self.search["sel"]] if res else None
        items = self.items(self.section)
        if not items:
            return None
        return items[min(self.sel[self.section], len(items) - 1)]

    def _task_of(self, obj):
        return obj.task if isinstance(obj, B.Item) else obj

    def _move_sel(self, delta):
        if self.search is not None:
            n = len(self.search["results"])
            self.search["sel"] = max(0, min(self.search["sel"] + delta, n - 1)) if n else 0
            return
        n = len(self.items(self.section))
        self.sel[self.section] = max(0, min(self.sel[self.section] + delta, n - 1)) if n else 0

    def _cycle(self, step):
        shown = [s for s in self._sections_shown() if s == B.PRIORITY or self.items(s)]
        i = shown.index(self.section) if self.section in shown else 0
        self.section = shown[(i + step) % len(shown)]

    def _run_search(self):
        self.search["results"] = B.search(self.vault.tasks, self.search["query"])
        self.search["sel"] = min(self.search["sel"], max(0, len(self.search["results"]) - 1))

    def open_note(self, task):
        if task is None:
            return
        uri = f"obsidian://open?vault={quote(self.cfg.vault_name)}&file={quote(task.path)}"
        try:
            if os.name == "nt":
                os.startfile(uri)  # noqa: S606 - a URI for the user's own Obsidian
            else:
                webbrowser.open(uri)
            self._say(self.t["opened"])
        except OSError as exc:
            self._say(str(exc))

    # --- keyboard ------------------------------------------------------------------
    def on_key(self, key):
        """Returns False to quit."""
        if key == "ctrl-c":
            return False
        if key == "resize":
            return True
        if self.help:
            self.help = False
            return key not in ("q", "Q")
        if self.prompt and key in ("y", "Y", "n", "N"):
            self.answer(key in ("y", "Y"))
            return True
        if self.prompt and self.prompt[0] == "close" and key == "esc":
            self.answer(False)
            return True
        if self.search is not None:
            return self._search_key(key)
        if key in ("q", "Q"):
            return False
        if key == "esc":
            if self.expanded:
                self.expanded = False
                return True
            return False
        sec = self.section
        if key == "tab":
            self._cycle(1)
        elif key == "shift-tab":
            self._cycle(-1)
        elif key in ("down", "j"):
            self._move_sel(1)
        elif key in ("up", "k"):
            self._move_sel(-1)
        elif key == "pagedown":
            self._move_sel(5)
        elif key == "pageup":
            self._move_sel(-5)
        elif key == "home":
            self._move_sel(-10 ** 6)
        elif key == "end":
            self._move_sel(10 ** 6)
        elif key in ("shift-up", "K", "shift-down", "J"):
            if sec != B.PRIORITY:
                self._say(self.t["pin_first"])
            else:
                i = self.sel[B.PRIORITY]
                self.move(i, i + (-1 if key in ("shift-up", "K") else 1))
        elif key == "p":
            if sec == B.PRIORITY:
                self.unpin(self.sel[B.PRIORITY])
            else:
                item = self.selected()
                self.pin(item.task if item else None)
        elif key in ("x", "delete") and sec == B.PRIORITY:
            self.unpin(self.sel[B.PRIORITY])
        elif key in (">", "<"):
            self.shift_day(self.selected(), 1 if key == ">" else -1)
        elif key == "c":
            self.ask_close(self.selected())
        elif key == "v":
            self.toggle_stale()
        elif key == "X":
            self.remove_gone()
        elif key == "enter":
            self.expanded = not self.expanded
        elif key == "o":
            item = self.selected()
            self.open_note(self._task_of(item) if item else None)
        elif key == "/":
            self.search = {"query": "", "results": [], "sel": 0}
        elif key == "h":
            self.hidden = not self.hidden
            if self.hidden:
                self._say(self.t["hidden"])
        elif key == "s":
            self.sync_now()
        elif key == "r":
            self.reload(force=True)
            self._next_fetch = 0
        elif key == "?":
            self.help = True
        return True

    def _search_key(self, key):
        s = self.search
        if key == "esc":
            self.search = None
        elif key == "enter":
            task = self.selected()
            self.search = None
            self.pin(task)
        elif key in ("down", "up", "pagedown", "pageup"):
            self._move_sel({"down": 1, "up": -1, "pagedown": 5, "pageup": -5}[key])
        elif key == "backspace":
            s["query"] = s["query"][:-1]
            self._run_search()
        elif len(key) == 1 and key.isprintable():
            s["query"] += key
            s["sel"] = 0
            self._run_search()
        return True

    # --- mouse ---------------------------------------------------------------------
    def on_mouse(self, ev: Mouse):
        hit = self.hit_at(ev.x, ev.y)
        if ev.kind in ("wheel-up", "wheel-down"):
            if hit and hit[0] in ("item", "header") and self.search is None:
                self.section = hit[1]
            self._move_sel(-1 if ev.kind == "wheel-up" else 1)
            return True
        if ev.kind == "press" and ev.button == 0:
            return self._press(ev, hit)
        if ev.kind == "drag" and self.drag:
            if not self.drag["active"] and ev.y != self.drag["row"]:
                self.drag["active"] = True
            if self.drag["active"]:
                self.drag["target"] = self._drop_target(hit)
            return True
        if ev.kind == "release" and self.drag:
            d, self.drag = self.drag, None
            if not d["active"]:
                return True
            if d["target"] is None:
                if hit and hit[0] in ("header", "item", "end") and hit[1] != d["from"]:
                    self._say(self.t["no_drop"])  # dropped on NEXT, MONTH, OVERDUE or NOW
                return True
            dest, index = d["target"]
            if dest == B.PRIORITY and d["from"] == B.PRIORITY:
                self.move(d["index"], index - (1 if index > d["index"] else 0))
            elif dest != d["from"]:
                self.send(d["item"], dest, index)
            return True
        return True

    def _press(self, ev, hit):
        if self.help:
            self.help = False
            return True
        now = time.monotonic()
        double = now - self._last_click[0] < DOUBLE_CLICK and self._last_click[1] == ev.y
        self._last_click = (now, ev.y)
        if not hit:
            return True
        kind = hit[0]
        if kind == "yes":
            self.answer(True)
        elif kind == "no":
            self.answer(False)
        elif kind == "header":
            self.section = hit[1]
        elif kind == "stale":
            self.toggle_stale()
        elif kind == "item":
            sec, idx = hit[1], hit[2]
            self.section, self.sel[sec] = sec, idx
            item = self.items(sec)[idx]
            if not item.gone and self._on_checkbox(ev):
                self._last_click = (0.0, -1)  # a click on the text right after is not a double-click
                self.ask_close(item)
                return True
            self.drag = {"key": item.key, "item": item, "from": sec, "index": idx, "row": ev.y,
                         "active": False, "target": None}
            if double:
                self.expanded = not self.expanded
                self.drag = None
        elif kind == "result":
            self.search["sel"] = hit[1]
            if self._on_checkbox(ev):
                self._last_click = (0.0, -1)
                self.ask_close(self.search["results"][hit[1]])
            elif double:
                self._search_key("enter")
        return True

    def _on_checkbox(self, ev):
        return ev.x < CHECK_COLS and ev.y in self.check_rows

    def _drop_target(self, hit):
        """Where a dragged task would land: (section, insert index), or None. Only PRIORITY
        has positions; in TODAY and TOMORROW the order comes from the dates."""
        if not hit:
            return None
        if hit[0] == "priority-end":
            return (B.PRIORITY, len(self.entries))
        if hit[0] in ("header", "item", "end") and hit[1] in DROP_TO:
            if hit[1] == B.PRIORITY:
                return (B.PRIORITY, hit[2] if hit[0] == "item" else 0)
            return (hit[1], 0)
        return None

    # --- drawing -------------------------------------------------------------------
    def _due(self, d):
        if d is None:
            return ""
        if d < self.today:
            return f"{RED}{d.strftime('%d/%m')}{RESET}"
        if d == self.today:
            return f"{YELLOW}{self.t['today']}{RESET}"
        if d == self.today + timedelta(days=1):
            return f"{YELLOW}{self.t['tomorrow']}{RESET}"
        return f"{DIM}{d.strftime('%d/%m')}{RESET}"

    def _text(self, task, fallback=""):
        if self.hidden:
            return "•" * 10
        return task.label if task else fallback

    def _row(self, item, idx, section, w):
        # Every task row starts with its [ ] box (a click there closes it); a gone task has none.
        lead = " " * (len(CHECKBOX) + 1) if item.gone else f"{GREY}{CHECKBOX}{RESET} "
        if section == B.PRIORITY:
            lead += f"{CYAN}{idx + 1:>2}{RESET} "
        if item.gone:
            text = f"{DIM}{self._text(None, item.entry.text)}{RESET}"
            return lr(lead + text, f"{RED}{self.t['gone']}{RESET}", w)
        return lr(lead + self._text(item.task), self._due(item.task.due), w)

    def _details(self, item, w):
        if self.hidden:
            return []
        task = item.task
        if task is None:
            return [f"{DIM}[[{item.entry.note}]]{RESET}"]
        lines = wrap(task.label, w)[:DETAIL_LINES - 1]
        meta = task.note_title + (f" · {task.due.strftime('%d/%m/%Y')}" if task.due else "")
        return lines + [f"{DIM}{meta}{RESET}"]

    def _header_line(self, s, w, focused):
        """`▸ NAME 3 ────`: the name in the section's colour, the count in its own colour
        (red for overdue tasks); magenta while a dragged task would drop here."""
        name = self.t["sections"][s].format(days=self.cfg.window_days)
        n = len(self.items(s))
        target = self.drag["target"] if self.drag and self.drag["active"] else None
        if target and target[0] == s and s != B.PRIORITY:
            color = MAGENTA + BOLD
        else:
            color = CYAN + BOLD if focused else DIM
        count = (DIM if not n else RED + BOLD if s == B.OVERDUE else YELLOW + BOLD) + str(n)
        lead = f"{'▸' if focused else '─'} {name} "
        rule = "─" * max(0, w - width(lead) - len(str(n)) - 2)
        return f"{color}{lead}{RESET}{count}{RESET}{color} {rule}{RESET}"

    def _section_lines(self, s, w, budget):
        """(text, hit) pairs for one section in at most `budget` lines."""
        items, focused = self.items(s), s == self.section and self.search is None
        end_hit = ("priority-end",) if s == B.PRIORITY else ("end", s)
        out = [(self._header_line(s, w, focused), ("header", s))]
        if budget <= 1:
            return out
        if not items:
            msg = self.t["empty_priority"] if s == B.PRIORITY else self.t["nothing"]
            return out + [(f"  {DIM}{msg}{RESET}", end_hit)]
        sel = min(self.sel[s], len(items) - 1)
        room = budget - 1
        details = self._details(items[sel], w - 4) if focused and self.expanded else []
        # Details never push every other row out: keep up to two neighbours visible.
        details = details[:max(1, room - 1 - min(len(items) - 1, 2))] if details else []
        visible = max(1, room - len(details))
        start = 0 if not focused else max(0, min(sel - visible // 2, len(items) - visible))
        end = min(len(items), start + visible)
        if end < len(items) and visible > 1:  # keep a line for "+N more"
            end -= 1
            if focused and sel >= end:
                start, end = start + 1, end + 1
        target = self.drag["target"] if self.drag and self.drag["active"] else None
        for i in range(start, end):
            line = self._row(items[i], i, s, w - 1)
            if focused and i == sel:
                text = f"{REVERSE} {pad(line, w - 1)}{RESET}"
            elif s == B.PRIORITY and target == (B.PRIORITY, i):
                text = f"{MAGENTA}▔{RESET}{line}"  # drop marker: lands above this row
            else:
                text = " " + line
            out.append((text, ("item", s, i)))
            if focused and i == sel:
                out += [(f"   {DIM}│{RESET} {d}", ("item", s, i)) for d in details]
        hidden = len(items) - end
        if hidden > 0:
            out.append((f"  {DIM}… +{hidden}{RESET}", end_hit))
        elif s == B.PRIORITY and self.drag and self.drag["active"]:
            # While dragging, a drop zone after the last task lets you drop at the end.
            mark = MAGENTA if target == (B.PRIORITY, len(self.entries)) else DIM
            out.append((f"  {mark}{'▁' * max(1, w - 4)}{RESET}", ("priority-end",)))
        return out[:budget]

    def _search_lines(self, w, room):
        s = self.search
        out = [(f"{CYAN}{BOLD}/ {RESET}{s['query']}{CYAN}▏{RESET}", None)]
        res = s["results"]
        if not s["query"]:
            return out + [(f"  {DIM}{self.t['search_hint']}{RESET}", None)]
        if not res:
            return out + [(f"  {DIM}{self.t['no_results']}{RESET}", None)]
        visible = max(1, room - 1)
        start = max(0, min(s["sel"] - visible // 2, len(res) - visible))
        for i in range(start, min(len(res), start + visible)):
            t = res[i]
            line = lr(f"{GREY}{CHECKBOX}{RESET} {self._text(t)}", f"{DIM}{t.note_title[:14]}{RESET}", w - 1)
            text = f"{REVERSE} {pad(line, w - 1)}{RESET}" if i == s["sel"] else " " + line
            out.append((text, ("result", i)))
        return out

    def _help_lines(self, w):
        rows = [(f"{CYAN}{BOLD}▸ ?{RESET}", None)]
        rows += [(f" {BOLD}{k:<9}{RESET}{v}", None) for k, v in self.t["help"]]
        return rows + [("", None), (f" {DIM}{self.t['help_close']}{RESET}", None)]

    def _header(self, w):
        bits = []
        overdue = (len(self.board.sections[B.OVERDUE]) + self.board.stale
                   if B.OVERDUE in self._sections_shown() else 0)
        if overdue:  # every overdue task, old ones included; in sight even when OVERDUE is last
            bits.append(f"{RED}{BOLD}⚠ {overdue}{RESET}")  # ⚠ draws wider than its cell: the space keeps it off the digit
        if self.busy:
            bits.append(f"{CYAN}{SPINNER[self.tick % 4]}{RESET}")
        if self.dirty_file:
            bits.append(f"{YELLOW}●{RESET}")
        if self.remote and self.remote.ahead:
            bits.append(f"{GREEN}↑{self.remote.ahead}{RESET}")
        if self.remote and self.remote.behind:
            bits.append(f"{RED}↓{self.remote.behind}{RESET}")
        if self.hidden:
            bits.append(f"{DIM}h{RESET}")
        bits.append(f"{DIM}{time.strftime('%H:%M')}{RESET}")
        return lr(f" {CYAN}{BOLD}{self.t['title']}{RESET}", " ".join(bits) + " ", w)

    def _close_question(self, task, w):
        """`close “text”?` on one line: the text is cut to fit, and stays hidden with `h`."""
        fmt = self.t["ask_close"]
        room = max(1, w - 1 - width(fmt.format(task="")))
        text = self._text(task)
        if width(text) > room:
            text = fit(text, room - 1).replace(RESET, "") + "…"
        return fmt.format(task=text)

    def _footer(self, w):
        if self.prompt:
            kind, q = self.prompt
            no = self.t["no"]
            if kind == "close":
                q, no = self._close_question(q, w), self.t["cancel"]
            yes, no = f" {GREEN}[{self.t['yes']}]{RESET}", f" {GREY}[{no}]{RESET}"
            # The buttons go on their own line when the question is long.
            return [(f" {YELLOW}{q}{RESET}", None), (yes + no, "buttons")]
        msg, until = self.flash
        if self.busy and self.busy != "check":  # the periodic fetch only spins in the header
            return [(f" {DIM}{self.t['syncing']}{RESET}", None)]
        if msg and time.monotonic() < until:
            return [(f" {DIM}{msg}{RESET}", None)]
        if self.search is not None:
            return [(f" {DIM}{self.t['search_hint']}{RESET}", None)]
        return [(f" {DIM}{self.t['hint']}{RESET}", None)]

    def _setup_lines(self, w):
        if not self.cfg.vault:
            return [(f" {line.format(path=self.cfg.path)}", None) for line in self.t["no_vault"]]
        return [(f" {RED}{self.t['vault_missing'].format(path=self.cfg.vault)}{RESET}", None)]

    def render(self, w, h):
        """Lines of one frame; also fills self.hits (screen row -> what is there)."""
        w = max(24, w)
        footer = self._footer(w)
        room = max(1, h - 1 - len(footer))
        if not self.cfg.vault or self.vault.error:
            body = self._setup_lines(w)
        elif self.help:
            body = self._help_lines(w)
        elif self.search is not None:
            body = self._search_lines(w, room)
        else:
            body = self._sections(w, room)
        body = body[:room]
        lines = [(self._header(w), None)] + body + [("", None)] * (room - len(body)) + footer
        self.hits, self.check_rows = {}, set()
        for row, (text, hit) in enumerate(lines):
            if hit == "buttons":
                yes_w = width(f" [{self.t['yes']}]")
                self.hits[row] = ("buttons", yes_w)
            elif hit:
                # A task's own row comes before its detail lines, which share its hit: only
                # that first row draws the [ ] box.
                if hit[0] in ("item", "result") and hit not in self.hits.values():
                    self.check_rows.add(row)
                self.hits[row] = hit
        return [fit(text, w) for text, _ in lines][:h]

    def _sections(self, w, room):
        shown = self._sections_shown()
        # The line for tasks overdue longer than stale_days sits right under OVERDUE; a click or v
        # lists them inside the section (and the same line hides them again).
        stale = []
        if self.board.stale:
            text = self.t["stale_hide" if self.show_stale else "stale"].format(n=self.board.stale,
                                                                                days=self.cfg.stale_days)
            stale = [(f"  {DIM}{text}{RESET}", ("stale",))]
        room -= len(stale)
        cap = {s: 1 + (min(UNFOCUSED_ROWS.get(s, 3), len(self.items(s))) if self.items(s) else
                       (1 if s == B.PRIORITY else 0)) for s in shown if s != self.section}
        if self.drag and self.drag["active"] and B.PRIORITY in cap:
            cap[B.PRIORITY] += 1  # room for the drop zone
        if sum(cap.values()) + 3 > room:
            cap = {s: 1 for s in cap}
        budget = {**cap, self.section: max(2, room - sum(cap.values()))}
        out = []
        for s in shown:
            out += self._section_lines(s, w, budget[s])
            if s == B.OVERDUE:
                out, stale = out + stale, []
        return out + stale  # OVERDUE hidden by the config: the line still shows, at the end

    # The footer buttons are one hit for the whole line; split it by column here.
    def hit_at(self, x, y):
        hit = self.hits.get(y)
        if hit and hit[0] == "buttons":
            return ("yes",) if x < hit[1] else ("no",)
        return hit


def _dedupe(entries):
    seen, out = set(), []
    for e in entries:
        if e.key not in seen:
            seen.add(e.key)
            out.append(e)
    return out
