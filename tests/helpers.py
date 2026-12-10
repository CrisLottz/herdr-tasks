import os
import shutil
import tempfile
from datetime import date

from htasks.config import Config

SAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_vault")
TODAY = date(2030, 1, 15)


class SampleVault:
    """A throwaway copy of tests/sample_vault and a Config pointing at it."""

    def __enter__(self):
        self.tmp = tempfile.mkdtemp(prefix="htasks-test-")
        self.root = os.path.join(self.tmp, "vault")
        shutil.copytree(SAMPLE, self.root)
        self.cfg = Config(vault=self.root, now_note="todo.md", skip_paths=["templates"], git_sync=False)
        return self

    def __exit__(self, *exc):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def path(self, rel):
        return os.path.join(self.root, rel)

    def read(self, rel):
        with open(self.path(rel), encoding="utf-8", newline="") as f:
            return f.read()

    def write(self, rel, text):
        with open(self.path(rel), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
