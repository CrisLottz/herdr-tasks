"""Thin wrapper over the Herdr CLI, plus the toggle that opens the panel.

Every CLI call prints JSON ({"id": ..., "result": {...}}); call() returns the
`result` part. Herdr injects HERDR_BIN_PATH into plugin commands and panes; we
fall back to `herdr` on PATH.
"""

import json
import os
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_ID = "herdr-tasks"
PANEL_TITLE = "herdr-tasks"
DASHBOARD_TITLE = "herdr-dashboard"  # if its sidebar is open, we stack under it
PANEL_COLS = 42


class HerdrError(RuntimeError):
    pass


def call(*args, timeout=5):
    exe = os.environ.get("HERDR_BIN_PATH", "herdr")
    try:
        out = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise HerdrError(str(exc)) from exc
    if out.returncode != 0:
        raise HerdrError((out.stderr or out.stdout).strip()[:200])
    return json.loads(out.stdout)["result"] if out.stdout.strip() else {}


def panes():
    return call("pane", "list")["panes"]


def _launch(pane_id, command):
    # `pane run` types the command into the pane's shell; this form parses the same
    # in PowerShell, cmd, bash, zsh and fish.
    boot = os.path.join(ROOT, "bootstrap.py")
    call("pane", "run", pane_id, f'python "{boot}" {command}')


def _current_pane():
    return os.environ.get("HERDR_PANE_ID") or call("pane", "current")["pane"]["pane_id"]


def is_ours(pane, title=PANEL_TITLE):
    return title in (pane.get("label"), pane.get("terminal_title_stripped"))


def _running_panel(pane_id):
    """True if our panel runs under the pane's shell, False if the shell is idle,
    None if the shell has not started yet. We look at the process tree because on
    Windows Herdr reports the shell as the foreground process even while Python runs."""
    import psutil
    pid = call("pane", "process-info", "--pane", pane_id)["process_info"].get("shell_pid")
    if not pid:
        return None
    try:
        for child in psutil.Process(pid).children(recursive=True):
            try:
                cmd = " ".join(child.cmdline())
            except psutil.Error:
                continue
            if "htasks" in cmd or ("bootstrap.py" in cmd and "herdr-tasks" in cmd):
                return True
    except psutil.NoSuchProcess:
        return None
    return False


def restore(wait=15.0):
    """Relaunch the panel in panes Herdr restored without their process (startup hook)."""
    pending = [p["pane_id"] for p in panes() if p.get("label") == PANEL_TITLE]
    deadline = time.monotonic() + wait
    while pending and time.monotonic() < deadline:
        for pane_id in list(pending):
            try:
                state = _running_panel(pane_id)
            except HerdrError:
                pending.remove(pane_id)
                continue
            if state is None:
                continue
            if state is False:
                _launch(pane_id, "panel")
            pending.remove(pane_id)
        if pending:
            time.sleep(1)


def toggle_panel():
    """Open the panel, or close it if this tab has one.

    Herdr splits relative to a pane, right or down. If the herdr-dashboard sidebar
    is open in this tab we split it down, so both share the right column;
    otherwise we take a column on the right edge, like the dashboard does."""
    target = _current_pane()
    all_panes = panes()
    tab = next(p["tab_id"] for p in all_panes if p["pane_id"] == target)
    mine = [p for p in all_panes if p["tab_id"] == tab and is_ours(p)]
    if mine:
        for p in mine:
            call("pane", "close", p["pane_id"])
        return
    dash = [p for p in all_panes if p["tab_id"] == tab and is_ours(p, DASHBOARD_TITLE)]
    if dash:
        new = call("pane", "split", "--pane", dash[0]["pane_id"], "--direction", "down",
                   "--ratio", "0.5", "--no-focus")["pane"]["pane_id"]
    else:
        layout = call("pane", "layout", "--pane", target)["layout"]
        area = layout["area"]
        right_edge = [p for p in layout["panes"] if p["rect"]["x"] + p["rect"]["width"] >= area["x"] + area["width"]]
        full = [p for p in right_edge if p["rect"]["height"] >= area["height"]]
        host = (full or sorted(right_edge, key=lambda p: p["rect"]["y"]))[0]
        cols = host["rect"]["width"]
        ratio = max(0.3, (cols - PANEL_COLS) / cols)
        new = call("pane", "split", "--pane", host["pane_id"], "--direction", "right",
                   "--ratio", f"{ratio:.4f}", "--no-focus")["pane"]["pane_id"]
    call("pane", "rename", new, PANEL_TITLE)
    _launch(new, "panel")


def open_popup():
    call("plugin", "pane", "open", "--plugin", PLUGIN_ID, "--entrypoint", "board")
