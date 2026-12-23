"""Settings: a small TOML file outside the repo, so nothing about your vault lives here.

Location (first match wins):
    $HERDR_TASKS_CONFIG
    Windows: %APPDATA%\\herdr-tasks\\config.toml
    Linux/macOS: $XDG_CONFIG_HOME/herdr-tasks/config.toml (default ~/.config/...)
"""

import os
from dataclasses import dataclass, field, fields

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover - 3.10
    import tomli as tomllib

TEMPLATE = """\
# herdr-tasks settings. Only `vault` is required.
vault = ""                      # absolute path to your Markdown / Obsidian vault

# order_file = "task_priority.md"   # where your priority list is saved (relative to the vault)
# now_note = "todo.md"              # a note whose "Now" section is shown as its own list
# now_heading = "Now"
# skip_paths = ["templates"]        # folders (relative to the vault) whose tasks are ignored
# only_prefixes = ["[WORK]"]        # show only tasks whose text starts with one of these (empty = all)
# sections = ["priority", "overdue", "today", "tomorrow", "next", "month", "now"]   # order on screen; leave one out to hide it
# priority_is_today = false         # true: pinning a task also gives it today's due date (PRIORITY = today's top)
# window_days = 7                   # how far ahead "Next" looks
# stale_days = 14                   # overdue tasks older than this are only counted
# lang = "en"                       # "en" or "es"
# start_hidden = false              # start with task texts hidden (press h to show)
# git_sync = true                   # offer commit + push after you reorder, and pull when the remote moved
# fetch_minutes = 5                 # how often to look at the remote (git fetch; never changes files)
# commit_message = "Reorder task priority"
# close_message = "Close task: {task}"   # commit message when you close a task; {task} = its text
# updated_field = "updated"         # frontmatter date bumped when the order file is saved ("" = off)
"""


@dataclass
class Config:
    vault: str = ""
    order_file: str = "task_priority.md"
    now_note: str = ""
    now_heading: str = "Now"
    skip_dirs: list = field(default_factory=lambda: [".git", ".obsidian", ".trash", ".github", ".claude",
                                                     "node_modules"])
    skip_paths: list = field(default_factory=list)
    only_prefixes: list = field(default_factory=list)
    sections: list = field(default_factory=lambda: ["priority", "overdue", "today", "tomorrow", "next", "month", "now"])
    priority_is_today: bool = False
    window_days: int = 7
    stale_days: int = 14
    lang: str = "en"
    start_hidden: bool = False
    git_sync: bool = True
    fetch_minutes: float = 5
    commit_message: str = "Reorder task priority"
    close_message: str = "Close task: {task}"
    updated_field: str = "updated"
    obsidian_vault: str = ""  # vault name for obsidian:// links; default: the vault folder's name
    path: str = ""            # where this config was read from

    @property
    def order_path(self):
        return os.path.join(self.vault, self.order_file)

    @property
    def vault_name(self):
        return self.obsidian_vault or os.path.basename(os.path.normpath(self.vault))


def config_path():
    if os.environ.get("HERDR_TASKS_CONFIG"):
        return os.environ["HERDR_TASKS_CONFIG"]
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "herdr-tasks", "config.toml")


def load(path=None):
    """Read the config; unknown keys are ignored, a missing file gives the defaults
    (with an empty vault, which the panel explains on screen)."""
    path = path or config_path()
    cfg = Config(path=path)
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except FileNotFoundError:
        return cfg
    known = {f.name for f in fields(Config)} - {"path"}
    for key, value in data.items():
        if key in known:
            setattr(cfg, key, value)
    if isinstance(cfg.only_prefixes, str):  # `only_prefixes = "[WORK]"`: one prefix, not its letters
        cfg.only_prefixes = [cfg.only_prefixes]
    cfg.vault = os.path.expanduser(cfg.vault) if cfg.vault else ""
    return cfg


def write_template(path=None, vault=""):
    """Create the config file if it does not exist; returns its path."""
    path = path or config_path()
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        # A TOML literal string ('...') keeps Windows backslashes as they are.
        text = TEMPLATE.replace('vault = ""', f"vault = '{vault}'") if vault else TEMPLATE
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    return path
