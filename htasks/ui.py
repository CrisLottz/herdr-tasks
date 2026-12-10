"""ANSI drawing helpers that count terminal cells, not characters.

Task texts carry emoji and accented letters, so width matters: 📅 takes two
cells, a combining accent takes none. Without this, rows with emoji would wrap
and push the whole panel down.
"""

import re
import unicodedata

RESET, BOLD, DIM, REVERSE, UNDERLINE = "\x1b[0m", "\x1b[1m", "\x1b[2m", "\x1b[7m", "\x1b[4m"
SPINNER = "◐◓◑◒"
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def fg(n):
    return f"\x1b[38;5;{n}m"


GREEN, YELLOW, RED, CYAN, ORANGE, GREY, BLUE, MAGENTA = (fg(n) for n in (42, 220, 196, 45, 214, 245, 75, 177))


def char_width(ch):
    if ch in "‍︎️" or unicodedata.combining(ch):
        return 0  # zero-width joiner, variation selectors, combining marks
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def width(s):
    """Cells `s` takes on screen, ignoring ANSI codes."""
    return sum(char_width(c) for c in ANSI_RE.sub("", s))


def fit(s, cols):
    """Cut `s` to `cols` cells without breaking ANSI codes or a wide character."""
    if width(s) <= cols:
        return s
    out, seen, i = [], 0, 0
    while i < len(s):
        m = ANSI_RE.match(s, i)
        if m:
            out.append(m.group())
            i = m.end()
            continue
        w = char_width(s[i])
        if seen + w > cols:
            break
        out.append(s[i])
        seen += w
        i += 1
    return "".join(out) + RESET


def pad(s, cols):
    """Cut or right-pad `s` to exactly `cols` cells."""
    s = fit(s, cols)
    return s + " " * max(0, cols - width(s))


def lr(left, right, cols):
    """`left` cut to leave room for `right`, which ends at the right edge."""
    room = cols - width(right) - (1 if right else 0)
    return pad(left, max(0, room)) + (" " + right if right else "")


def wrap(text, cols):
    """Word-wrap plain text to `cols` cells (long words are cut)."""
    lines, line = [], ""
    for word in text.split():
        while width(word) > cols:
            if line:
                lines.append(line)
                line = ""
            cut = fit(word, cols).replace(RESET, "")
            lines.append(cut)
            word = word[len(cut):]
        candidate = f"{line} {word}" if line else word
        if width(candidate) <= cols:
            line = candidate
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines or [""]
