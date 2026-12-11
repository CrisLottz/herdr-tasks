"""Group tasks into the panel's sections. Pure data, no drawing.

Sections, in order: PRIORITY (your list, in your order), OVERDUE, TODAY, TOMORROW,
NEXT (the rest of the coming `window_days`), MONTH (after NEXT, until the end of the
calendar month), NOW (the "Now" heading of one note).
A task appears once, in the first section that takes it, so a pinned task with a
due date shows only in PRIORITY. Overdue tasks older than `stale_days` go to
`stale_items` instead of OVERDUE: the panel counts them and lists them on demand (v).
"""

from dataclasses import dataclass, field
from datetime import timedelta

PRIORITY, OVERDUE, TODAY, TOMORROW, NEXT, NOW, MONTH = range(7)
SECTION_IDS = ("priority", "overdue", "today", "tomorrow", "next", "now", "month")


@dataclass
class Item:
    task: object = None   # vault.Task, or None for a pinned task that no longer exists
    entry: object = None  # order.Entry when the item is pinned

    @property
    def gone(self):
        return self.task is None

    @property
    def key(self):
        return self.entry.key if self.entry is not None else self.task.key


@dataclass
class Board:
    sections: list = field(default_factory=lambda: [[] for _ in SECTION_IDS])
    stale_items: list = field(default_factory=list)  # overdue for more than stale_days, oldest first

    @property
    def stale(self):
        return len(self.stale_items)


def build(tasks, entries, today, window_days=7, stale_days=14):
    by_key = {}
    for t in tasks:
        by_key.setdefault(t.key, t)  # two identical tasks in one note: the first one wins
    board, shown = Board(), set()
    for e in entries:
        if e.key in shown:
            continue  # the same task pinned twice: keep the higher place
        shown.add(e.key)
        board.sections[PRIORITY].append(Item(by_key.get(e.key), e))

    rest = [t for t in tasks if t.key not in shown]
    dated = sorted((t for t in rest if t.due), key=lambda t: (t.due, t.label.lower()))
    tomorrow = today + timedelta(days=1)
    horizon, stale_limit = today + timedelta(days=window_days), today - timedelta(days=stale_days)
    for t in dated:
        if t.key in shown:
            continue
        if t.due < stale_limit:
            board.stale_items.append(Item(t))
            shown.add(t.key)
            continue
        section = (OVERDUE if t.due < today else TODAY if t.due == today else TOMORROW if t.due == tomorrow
                   else NEXT if t.due <= horizon
                   else MONTH if (t.due.year, t.due.month) == (today.year, today.month) else None)
        if section is not None:
            board.sections[section].append(Item(t))
            shown.add(t.key)
    for t in rest:
        if t.in_now and t.key not in shown:
            board.sections[NOW].append(Item(t))
            shown.add(t.key)
    return board


def search(tasks, query, limit=200):
    """Tasks whose text or note contains every word of `query` (case-insensitive)."""
    words = query.lower().split()
    if not words:
        return []
    out = []
    for t in tasks:
        hay = f"{t.label} {t.note_title} {t.note}".lower()
        if all(w in hay for w in words):
            out.append(t)
            if len(out) >= limit:
                break
    return out
