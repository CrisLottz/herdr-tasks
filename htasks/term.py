"""Keyboard and mouse input for Windows and POSIX terminals.

poll() returns a list of events: key names ("up", "shift-down", "tab", "enter",
"esc", "q", ...) as strings, and Mouse(kind, button, x, y) for the mouse, with
0-based cell coordinates. Mouse kinds: "press", "release", "drag" (moved with a
button held), "wheel-up", "wheel-down".

How the mouse reaches us: we ask the terminal for "SGR mouse reporting" by
printing ESC[?1000h (clicks), ESC[?1002h (drag) and ESC[?1006h (SGR encoding).
The terminal, or Herdr in front of it, then sends ESC[<b;x;yM on press and
...m on release.

- POSIX: the terminal goes into cbreak mode and we parse those bytes.
- Windows: we read console input records (ReadConsoleInputW). Depending on the
  console mode and the host, the mouse arrives either as MOUSE_EVENT records or
  as the same VT bytes inside key records; both paths end in the same events.
"""

import os
import sys
import time
from dataclasses import dataclass

MOUSE_ON = "\x1b[?1000h\x1b[?1002h\x1b[?1006h"
MOUSE_OFF = "\x1b[?1006l\x1b[?1002l\x1b[?1000l"

CSI_KEYS = {"A": "up", "B": "down", "C": "right", "D": "left", "H": "home", "F": "end", "Z": "shift-tab"}
TILDE_KEYS = {"1": "home", "2": "insert", "3": "delete", "4": "end", "5": "pageup", "6": "pagedown",
              "7": "home", "8": "end"}
PLAIN = {"\t": "tab", "\r": "enter", "\n": "enter", "\x7f": "backspace", "\x08": "backspace",
         "\x03": "ctrl-c"}


@dataclass(frozen=True)
class Mouse:
    kind: str
    button: int
    x: int
    y: int


def _modified(name, params):
    """ESC[1;2A is Shift+Up: the second parameter is 1 + modifier bits (1 = Shift)."""
    parts = params.split(";")
    if len(parts) == 2 and parts[1].isdigit() and (int(parts[1]) - 1) & 1:
        return "shift-" + name
    return name


def _sgr_mouse(params, final):
    try:
        b, x, y = (int(p) for p in params.split(";"))
    except ValueError:
        return None
    x, y = x - 1, y - 1
    if b & 64:
        return Mouse("wheel-up" if (b & 3) == 0 else "wheel-down", 0, x, y)
    button = b & 3
    if b & 32:
        return Mouse("drag", button, x, y)
    return Mouse("press" if final == "M" else "release", button, x, y)


class VTParser:
    """Turns terminal input text into events. Keeps an incomplete escape sequence
    for the next call; a lone ESC becomes "esc" once nothing follows it."""

    def __init__(self):
        self.pending = ""

    def feed(self, data):
        buf, out, i = self.pending + data, [], 0
        self.pending = ""
        while i < len(buf):
            ch = buf[i]
            if ch != "\x1b":
                out.append(PLAIN.get(ch, ch))
                i += 1
                continue
            if i + 1 >= len(buf):
                self.pending = buf[i:]  # maybe the start of a sequence: wait for more
                break
            nxt = buf[i + 1]
            if nxt == "[":
                j = i + 2
                while j < len(buf) and not ("\x40" <= buf[j] <= "\x7e"):
                    j += 1
                if j >= len(buf):
                    self.pending = buf[i:]
                    break
                params, final = buf[i + 2:j], buf[j]
                i = j + 1
                if params.startswith("<") and final in "Mm":
                    ev = _sgr_mouse(params[1:], final)
                    if ev:
                        out.append(ev)
                elif final in CSI_KEYS:
                    out.append(_modified(CSI_KEYS[final], params))
                elif final == "~":
                    out.append(TILDE_KEYS.get(params.split(";")[0], "unknown"))
                continue
            if nxt == "O":
                if i + 2 >= len(buf):
                    self.pending = buf[i:]
                    break
                out.append(CSI_KEYS.get(buf[i + 2], "unknown"))
                i += 3
                continue
            out.append("esc")  # ESC followed by something else: Esc, then that key
            i += 1
        return out

    def flush(self):
        """Nothing came after a pending ESC: it was the Esc key."""
        if self.pending == "\x1b":
            self.pending = ""
            return ["esc"]
        return []


class Input:
    """Context manager: raw input + mouse reporting on enter, restored on exit."""

    def __init__(self, mouse=True):
        self.mouse = mouse
        self.vt = VTParser()
        self._saved = None
        self._buttons = 0  # Windows: last mouse button state, to tell press from release

    def __enter__(self):
        if os.name == "nt":
            self._win_enter()
        elif sys.stdin.isatty():
            import termios
            import tty
            self._saved = termios.tcgetattr(sys.stdin)
            tty.setcbreak(sys.stdin.fileno())
        if self.mouse:
            sys.stdout.write(MOUSE_ON)
            sys.stdout.flush()
        return self

    def __exit__(self, *exc):
        if self.mouse:
            sys.stdout.write(MOUSE_OFF)
            sys.stdout.flush()
        if os.name == "nt":
            self._win_exit()
        elif self._saved is not None:
            import termios
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, self._saved)

    def poll(self, timeout):
        """Wait up to `timeout` seconds; return the events that arrived."""
        events = self._poll_windows(timeout) if os.name == "nt" else self._poll_posix(timeout)
        if not events and self.vt.pending:
            time.sleep(0.03)
            more = self._poll_windows(0) if os.name == "nt" else self._poll_posix(0)
            events = more or self.vt.flush()
        return events

    # --- POSIX -------------------------------------------------------------------
    def _poll_posix(self, timeout):
        import select
        fd = sys.stdin.fileno()
        ready, _, _ = select.select([fd], [], [], timeout)
        if not ready:
            return []
        return self.vt.feed(os.read(fd, 4096).decode("utf-8", "replace"))

    # --- Windows -----------------------------------------------------------------
    def _win_enter(self):
        import ctypes
        import ctypes.wintypes as wt
        self._k32 = ctypes.windll.kernel32
        self._h = self._k32.GetStdHandle(-10)
        self._old_mode = wt.DWORD()
        self._k32.GetConsoleMode(self._h, ctypes.byref(self._old_mode))
        # EXTENDED_FLAGS (turns Quick Edit off, or clicks would select text instead of
        # reaching us) | WINDOW_INPUT | MOUSE_INPUT | VIRTUAL_TERMINAL_INPUT. Line input,
        # echo and Ctrl+C processing are off: we get every key as it is pressed.
        self._k32.SetConsoleMode(self._h, 0x0080 | 0x0008 | 0x0010 | 0x0200)
        os.system("")  # turn on ANSI escape processing for output

    def _win_exit(self):
        self._k32.SetConsoleMode(self._h, self._old_mode.value)

    def _poll_windows(self, timeout):
        import ctypes
        end = time.monotonic() + timeout
        n = ctypes.c_ulong()
        while True:
            self._k32.GetNumberOfConsoleInputEvents(self._h, ctypes.byref(n))
            if n.value:
                return self._read_records()
            if time.monotonic() >= end:
                return []
            time.sleep(0.01)

    def _read_records(self):
        import ctypes
        recs, n = (_REC * 128)(), ctypes.c_ulong()
        self._k32.ReadConsoleInputW(self._h, recs, 128, ctypes.byref(n))
        events, text = [], ""
        for r in recs[: n.value]:
            if r.type == 1:  # KEY_EVENT
                k = r.ev.key
                if not k.down:
                    continue
                if k.char != "\x00":
                    ch = "shift-tab" if k.char == "\t" and k.state & 0x10 else None
                    if ch:
                        events += self.vt.feed(text) + [ch]
                        text = ""
                    else:
                        text += k.char * max(1, k.repeat)
                else:
                    name = WIN_VK.get(k.vk)
                    if name:
                        if k.state & 0x10 and name in ("up", "down"):
                            name = "shift-" + name
                        events += self.vt.feed(text) + [name] * max(1, k.repeat)
                        text = ""
            elif r.type == 2:  # MOUSE_EVENT
                events += self.vt.feed(text)
                text = ""
                ev = self._win_mouse(r.ev.mouse)
                if ev:
                    events.append(ev)
            elif r.type == 4:  # WINDOW_BUFFER_SIZE_EVENT
                events += self.vt.feed(text) + ["resize"]
                text = ""
        return events + self.vt.feed(text)

    def _win_mouse(self, m):
        left = m.buttons & 1
        if m.flags & 4:  # MOUSE_WHEELED: the high word is the signed wheel delta
            delta = ctypes_short(m.buttons >> 16)
            return Mouse("wheel-up" if delta > 0 else "wheel-down", 0, m.x, m.y)
        if m.flags & 1:  # MOUSE_MOVED
            return Mouse("drag", 0, m.x, m.y) if left else None
        was = self._buttons & 1
        self._buttons = m.buttons
        if left and (not was or m.flags & 2):  # press, or the second press of a double click
            return Mouse("press", 0, m.x, m.y)
        if was and not left:
            return Mouse("release", 0, m.x, m.y)
        if m.buttons & 2 and not m.flags:
            return Mouse("press", 2, m.x, m.y)
        return None


def ctypes_short(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


WIN_VK = {0x26: "up", 0x28: "down", 0x25: "left", 0x27: "right", 0x24: "home", 0x23: "end",
          0x21: "pageup", 0x22: "pagedown", 0x2E: "delete"}

if os.name == "nt":
    import ctypes
    import ctypes.wintypes as wt

    class _KEY(ctypes.Structure):
        _fields_ = [("down", wt.BOOL), ("repeat", wt.WORD), ("vk", wt.WORD), ("scan", wt.WORD),
                    ("char", wt.WCHAR), ("state", wt.DWORD)]

    class _MOUSE(ctypes.Structure):
        _fields_ = [("x", wt.SHORT), ("y", wt.SHORT), ("buttons", wt.DWORD), ("state", wt.DWORD),
                    ("flags", wt.DWORD)]

    class _EV(ctypes.Union):
        _fields_ = [("key", _KEY), ("mouse", _MOUSE), ("pad", ctypes.c_byte * 16)]

    class _REC(ctypes.Structure):
        _fields_ = [("type", wt.WORD), ("ev", _EV)]
