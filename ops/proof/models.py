"""A small dbt project with the macros of the platform, for the proof of a macro.

    with Store() as store, Models({"silver/x/areas.sql": "select 'PL' as area"}, macros={"rule.sql": "..."}) as project:
        store.put("silver.areas", [{"area": "DE"}])
        printed = project.build(fails=True)

The project is a folder of its own beside nothing else: dbt_project.yml, profiles.yml and warehouse/macros as they are,
with these models. Of the rules in macros/rules only the folder `operations` is taken, so the rules of the parts do not
judge the made-up tables; a proof of such a rule names its file in `rules`. `files` are more files, by their path in
warehouse/. The tables stand in the store (ops/proof/store.py) as silver.<name> and gold.<name>.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from ops.proof.store import ProofError, environment

ROOT = Path(__file__).resolve().parents[2]
SECONDS = 300  # one command of dbt


def once[T](make: Callable[[], T]) -> Callable[[], T]:
    """Makes a value when it is first asked for; when that breaks, every asker gets the same fault."""
    made: list[T] = []
    fault: list[Exception] = []

    def ask() -> T:
        if not made and not fault:
            try:
                made.append(make())
            except Exception as error:
                fault.append(error)
        if fault:
            raise fault[0]
        return made[0]

    return ask


class Models(AbstractContextManager["Models"]):
    """`folder` is the copy of warehouse/."""

    def __init__(
        self,
        models: dict[str, str],
        *,
        macros: dict[str, str] | None = None,
        files: dict[str, str] | None = None,
        rules: Iterable[str] = (),
    ) -> None:
        self._texts = {f"models/{name}": text for name, text in models.items()}
        self._texts |= {f"macros/proof/{name}": text for name, text in (macros or {}).items()} | (files or {})
        self._rules = tuple(rules)

    def __enter__(self) -> Models:
        self._home = tempfile.TemporaryDirectory()
        self.folder = Path(self._home.name) / "warehouse"
        source = ROOT / "warehouse"
        shutil.copytree(source / "macros", self.folder / "macros", ignore=shutil.ignore_patterns("rules"))
        wanted = [
            *(source / "macros/rules/operations").glob("*.sql"),
            *(source / "macros/rules" / r for r in self._rules),
        ]
        for path in [source / "dbt_project.yml", source / "profiles.yml", *wanted]:
            copy = self.folder / path.relative_to(source)
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(path, copy)
        shutil.copy(ROOT / "requirements.txt", self._home.name)
        for name, text in self._texts.items():
            self.write(name, text)
        return self

    def __exit__(self, *_: object) -> None:
        self._home.cleanup()

    def write(self, name: str, text: str) -> None:
        """Writes or replaces a file of the project."""
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    @staticmethod
    def why(printed: str, name: str) -> str | None:
        """The reason that dbt printed for a model whose build failed, on one line; None when it did not fail."""
        lines = [re.sub(r"^\d\d:\d\d:\d\d", "", line).strip() for line in printed.splitlines()]
        starts = [i for i, line in enumerate(lines) if re.search(rf"in model {re.escape(name)} \(", line)]
        if not starts:
            return None
        text = lines[starts[-1] + 1 :]
        end = next((i for i, line in enumerate(text) if not line or line.startswith(">")), len(text))
        return " ".join(text[:end])

    def build(self, *names: str, fails: bool = False, full: bool = False) -> str:
        """Builds these models, or all, with dbt; gives what it printed."""
        command = ["dbt", "build", "--project-dir", ".", "--profiles-dir", ".", "--no-use-colors"]
        command += [*(["--select", *names] if names else []), *(["--full-refresh"] if full else [])]
        env = {**environment(), "PYTHONPATH": str(ROOT), "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
        done = subprocess.run(
            command, cwd=self.folder, env=env, capture_output=True, text=True, timeout=SECONDS, check=False
        )
        if (done.returncode != 0) != fails:
            raise ProofError(f"dbt ended with {done.returncode}\n{done.stdout[-1200:]}{done.stderr[-600:]}")
        return done.stdout
