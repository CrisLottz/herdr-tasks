"""Command line: python bootstrap.py <command>

    panel            the task panel (what the pane and the popup run)
    toggle           open/close the panel in the current Herdr tab
    open-popup       open the panel as a floating Herdr popup
    restore          relaunch the panel in panes Herdr restored empty (plugin startup hook)
    list             print the board once as plain text (no Herdr needed)
    config [VAULT]   show the config file path; creates it (with VAULT) if missing
"""

import sys
from datetime import date

from . import config, herdr
from .board import SECTION_IDS, build


def print_board(cfg):
    from .order import OrderFile
    from .vault import Vault, has_prefix
    v = Vault(cfg)
    v.scan()
    if v.error:
        sys.exit(f"herdr-tasks: {v.error}: {cfg.vault or '(empty)'} (config: {cfg.path})")
    order = OrderFile(cfg.order_path, cfg.updated_field)
    order.load()
    entries = [e for e in order.entries if has_prefix(e.text, cfg.only_prefixes)]
    board = build(v.tasks, entries, date.today(), cfg.window_days, cfg.stale_days)
    sys.stdout.reconfigure(encoding="utf-8")
    for name, items in zip(SECTION_IDS, board.sections):
        print(f"== {name} ({len(items)})")
        for i, it in enumerate(items, 1):
            due = f"  [{it.task.due}]" if it.task and it.task.due else ""
            print(f"{i:>3}. {it.task.label if it.task else '(gone) ' + it.entry.text}{due}")
    if board.stale:
        print(f"== overdue for more than {cfg.stale_days} days ({board.stale})")
        for i, it in enumerate(board.stale_items, 1):
            print(f"{i:>3}. {it.task.label}  [{it.task.due}]")
    print(f"{len(v.tasks)} open tasks in {cfg.vault}")


def main():
    args = sys.argv[1:] or ["panel"]
    cmd = args[0]
    if cmd in ("toggle", "open-popup", "restore"):
        try:
            {"toggle": herdr.toggle_panel, "open-popup": herdr.open_popup, "restore": herdr.restore}[cmd]()
        except herdr.HerdrError as exc:
            sys.exit(f"herdr-tasks: {exc}")
        except (KeyError, StopIteration, ValueError, TypeError) as exc:
            sys.exit(f"herdr-tasks: unexpected answer from herdr ({type(exc).__name__}: {exc}); "
                     "is it running and at least 0.9.5?")
        return
    if cmd == "config":
        print(config.write_template(vault=args[1] if len(args) > 1 else ""))
        return
    cfg = config.load()
    if cmd == "list":
        print_board(cfg)
        return
    if cmd != "panel":
        sys.exit(__doc__)
    from .app import run
    from .panel import Panel
    run(Panel(cfg), herdr.PANEL_TITLE)


if __name__ == "__main__":
    main()
