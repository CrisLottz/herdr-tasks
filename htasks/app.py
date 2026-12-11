"""The draw loop: no TUI framework, just ANSI.

Every frame moves the cursor home (ESC[H), rewrites each line, clears the rest of
it (ESC[K) and everything below (ESC[J). Nothing is cleared first, so there is no
flicker. Input redraws at once; data refreshes once a second.
"""

import os
import shutil
import sys
import time

from .term import Input, Mouse
from .ui import RESET, fit


def run(app, title, interval=1.0, mouse=True):
    if os.name == "nt":
        os.system("")  # ANSI escape processing in the Windows console
    sys.stdout.reconfigure(encoding="utf-8")
    # ESC]0;..BEL sets the terminal title (Herdr shows it; we use it to find our pane);
    # ESC[?25l hides the cursor; ESC[2J clears once at start.
    sys.stdout.write(f"\x1b]0;{title}\x07\x1b[?25l\x1b[2J")
    next_update, dirty, last_size = 0.0, True, None
    try:
        with Input(mouse=mouse) as inp:
            while True:
                now = time.monotonic()
                if now >= next_update:
                    app.update()
                    next_update = now + interval
                    dirty = True
                for ev in inp.poll(max(0.0, min(0.05, next_update - now))):
                    keep = app.on_mouse(ev) if isinstance(ev, Mouse) else app.on_key(ev)
                    if keep is False:
                        return
                    dirty = True
                size = shutil.get_terminal_size((40, 24))
                if dirty or size != last_size:
                    last_size = size
                    # Leave the last column empty: writing into it makes some consoles wrap.
                    cols = max(10, size.columns - 1)
                    lines = app.render(cols, size.lines)[: size.lines]
                    sys.stdout.write("\x1b[H" + "\n".join(fit(l, cols) + "\x1b[K" for l in lines) + "\x1b[J")
                    sys.stdout.flush()
                    dirty = False
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\x1b[?25h" + RESET + "\n")
        sys.stdout.flush()
