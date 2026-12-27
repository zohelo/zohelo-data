"""A small repository with a branch, for checks that treat changed files in another way.

    from ops.proof.branch import Branch

    with Branch({"ingestion/a.py": "old"}) as branch:
        branch.write("ingestion/a.py", "new")
        faults = check_pull_request(branch.root)

What it begins with is the branch `origin/main`; what is written later is committed on a branch of its own. No setting
of the job that runs the check is passed on.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
import os
from pathlib import Path
import subprocess
import tempfile
from unittest import mock

WHO = ["-c", "user.name=proof", "-c", "user.email=proof@example.org", "-c", "commit.gpgsign=false"]


class Branch(AbstractContextManager["Branch"]):
    """The folder `root` holds the files, each given by its path and its text."""

    def __init__(self, files: dict[str, str]) -> None:
        self._folder = tempfile.TemporaryDirectory()
        self._names = mock.patch.dict(os.environ)
        self.root = Path(self._folder.name).resolve()
        self._files = files

    def __enter__(self) -> Branch:
        self._names.start()
        for name in [name for name in os.environ if name.startswith("GIT")]:
            del os.environ[name]
        self._git("init", "-q", "-b", "main")
        self._save(self._files)
        self._git("update-ref", "refs/remotes/origin/main", "HEAD")
        self._git("checkout", "-q", "-b", "work")
        return self

    def __exit__(self, *_: object) -> None:
        self._names.stop()
        self._folder.cleanup()

    def write(self, name: str, text: str) -> None:
        """Adds or changes one file on the branch."""
        self._save({name: text})

    def remove(self, name: str) -> None:
        """Takes one file away on the branch."""
        (self.root / name).unlink()
        self._save({})

    def _save(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self._git("add", "-A")
        self._git("commit", "-q", "--allow-empty", "-m", "files")

    def _git(self, *words: str) -> None:
        subprocess.run(["git", *WHO, *words], cwd=self.root, check=True, capture_output=True)
