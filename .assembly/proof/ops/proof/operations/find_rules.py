"""Scenario check of OPER-037: the rules of the parts are found by the name of their function.

Written by the architect before the code. ops/runs/find_rules.py, what a file with a rule holds and the three lines of
ops/runs/steps.yaml are described in .assembly/agreed/ops/runs/find_rules.py. The command prints every file with a rule
on a line of its own, then "passed, 1 rule started" ("2 rules" for more); a fault is printed as "failed: <file>: <text>"
and a rule that breaks off as "failed: <file> broke off: <error>". `list` prints the files and then "2 rules".
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import importlib
import io
import os
from pathlib import Path
import tempfile
from textwrap import dedent
from typing import Any
from unittest import mock

import yaml

from ops.proof.cases import Cases
from ops.proof.store import Store

PROVES = ["ops/runs/find_rules.py", "ops/runs/steps.yaml"]
ONE = "warehouse/sample_rules/one.py"
CHECK = "def check_pull_request(root):\n    return {}\n"
KNOWS_ONE = dedent("""
    from pathlib import Path

    def before_replace(table, new, source):
        with open(Path(__file__).with_name("got.txt"), "a") as file:
            print(table, new, *source, file=file)
        if table != "silver.dbw_observations":
            return "yes"
        code = Path(new).read_text()
        return "yes" if code == "a" else f"no: unknown code {code}"
""")
AFTER = dedent("""
    from pathlib import Path

    def after_build(db):
        with open(Path(__file__).with_name("got.txt"), "a") as file:
            print("started", file=file)
        lost = db.execute("select count(*) from silver.codes c anti join gold.dim_code d using (code)").fetchone()[0]
        return [f"{lost} codes without a match"] if lost else []
""")


@contextmanager
def parts(files: dict[str, str]) -> Iterator[Path]:
    """A folder with these files, read by the program instead of the repository; the summary of the run is SUMMARY."""
    module = importlib.import_module("ops.runs.find_rules")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text)
        with (
            mock.patch.object(module, "ROOT", root),
            mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(root / "SUMMARY")}),
        ):
            yield root


def entry(place: str) -> Any:
    """The function that ops/runs/steps.yaml starts at this place or time."""
    lines = yaml.safe_load(Path("ops/runs/steps.yaml").read_text())
    found = [
        line["run"] for line in lines.values() if isinstance(line, dict) and place in (line.get("at"), line.get("when"))
    ]
    found = [run for run in found if run.startswith("ops.runs.find_rules:")]
    assert len(found) == 1, f"{len(found)} lines for {place} in ops/runs/steps.yaml"
    return getattr(importlib.import_module("ops.runs.find_rules"), found[0].partition(":")[2])


def command(files: dict[str, str], what: str = "check_pull_request") -> str:
    """The lines that the command prints for these files, and how it ends."""
    module = importlib.import_module("ops.runs.find_rules")
    printed = io.StringIO()
    with parts(files) as root, redirect_stdout(printed), redirect_stderr(printed):
        code = module.main([what, "--root", str(root)])
    return " / ".join([*printed.getvalue().replace(f"{root}/", "").splitlines(), str(code)])


def in_the_check(files: dict[str, str]) -> str:
    """The step of the pull request: how it ends, and which of the words stand in the summary."""
    with parts(files) as root, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        code = entry("a pull request")()
        summary = (root / "SUMMARY").read_text() if (root / "SUMMARY").exists() else ""
    return f"{code or 0}, summary names {[word for word in (ONE, 'page a has no address') if word in summary]}"


def offered(table: str, code: str, files: dict[str, str] | None = None) -> str:
    """The answer about a new part, as a program that builds file by file gets it."""
    with parts(files or {ONE: KNOWS_ONE}) as root:
        (root / "new.parquet").write_text(code)
        answer = entry("before_replace")(table, root / "new.parquet", [root / "a.parquet", root / "b.parquet"])
        got = (root / ONE).with_name("got.txt")
        given = got.read_text().replace(f"{root}/", "").strip() if got.exists() else "nothing"
    word, _, reason = answer.partition(": ")
    if word == "no":
        return f'the part is refused: "{reason.partition(": ")[2]}" by {reason.partition(": ")[0]}; got {given}'
    return f'"{answer}", the block is replaced; got {given}'


def by_file() -> str:
    """The answers of three files, two of them with the same name."""
    module = importlib.import_module("ops.runs.find_rules")
    rule = "def before_replace(table, new, source):\n    return {!r}\n"
    files = {
        "a/rows.py": rule.format("yes"),
        "b/keys.py": rule.format("yes: 2 late"),
        "c/rows.py": rule.format("no: x"),
    }
    with parts(files) as root:
        answers = module.before_replace("silver.a", root / "new.parquet", [])
        return f"{sorted(answers.items())}; {entry('before_replace')('silver.a', root / 'new.parquet', [])}"


def notes() -> str:
    """Two rules that agree, one of them with a note."""
    rule = "def before_replace(table, new, source):\n    return {!r}\n"
    with parts({"a/rows.py": rule.format("yes"), "b/keys.py": rule.format("yes: 2 late")}) as root:
        return str(entry("before_replace")("silver.a", root / "new.parquet", []))


def after(store: Store) -> str:
    """The end of a build with three codes that the shared list does not have."""
    store.put("silver.codes", [{"code": code} for code in "abcde"])
    store.put("gold.dim_code", [{"code": code} for code in "ab"])
    with parts({ONE: AFTER}) as root, redirect_stdout(io.StringIO()):
        entry("end")({"silver.codes": "built"})
        summary = (root / "SUMMARY").read_text()
        times = (root / ONE).with_name("got.txt").read_text().count("started")
    text = "3 codes without a match"
    return f"{'the text' if text in summary and 'one' in summary else 'nothing'} in the summary, started {times} time"


def broken(place: str) -> str:
    """A rule that breaks off at each of the places."""
    text = "def {}(*given):\n    raise ValueError('no such column')\n"
    try:
        if place == "check_pull_request":
            return command({ONE: text.format(place)})
        with parts({ONE: text.format(place)}) as root:
            if place == "before_replace":
                return str(entry(place)("silver.a", root / "new.parquet", []))
            with mock.patch("ops.runs.find_rules.connect", return_value=None):
                return str(entry("end")({}))
    except importlib.import_module("ops.runs.find_rules").RuleError as error:
        return f"failed: {error}"


def main() -> int:
    """All scenarios of OPER-037."""
    cases = Cases()
    text = CHECK.format('["page a has no address"]')
    cases.same(
        "S-OPER-037-1",
        "1 text returned",
        found=lambda: command({ONE: text}),
        expected=f"{ONE} / failed: warehouse/sample_rules/one.py: page a has no address / 1",
    )
    cases.same(
        "S-OPER-037-1",
        "in the check",
        found=lambda: in_the_check({ONE: text}),
        expected=f"1, summary names ['{ONE}', 'page a has no address']",
    )
    good = CHECK.format("[]")
    cases.same(
        "S-OPER-037-2",
        "0 texts",
        found=lambda: command({ONE: good}),
        expected=f"{ONE} / passed, 1 rule started / 0",
    )
    cases.same(
        "S-OPER-037-2", "in the check", found=lambda: in_the_check({ONE: good}), expected=f"0, summary names ['{ONE}']"
    )
    cases.same(
        "S-OPER-037-2",
        "it reads the folder it is given",
        found=lambda: command({ONE: CHECK.format("[] if (root / 'x.txt').exists() else ['no x']"), "x.txt": ""}),
        expected=f"{ONE} / passed, 1 rule started / 0",
    )
    given = "new.parquet a.parquet b.parquet"
    cases.same(
        "S-OPER-037-3",
        "silver.dbw_observations, code q",
        found=lambda: offered("silver.dbw_observations", "q"),
        expected='the part is refused: "unknown code q" by one; got silver.dbw_observations ' + given,
    )
    cases.same(
        "S-OPER-037-3",
        "gold.fact_population_annual",
        found=lambda: offered("gold.fact_population_annual", "q"),
        expected='"yes", the block is replaced; got gold.fact_population_annual ' + given,
    )
    cases.same(
        "S-OPER-037-3",
        "several files",
        found=by_file,
        expected="[('c/rows', 'no: x'), ('keys', 'yes: 2 late'), ('rows', 'yes')]; no: c/rows: x",
    )
    cases.same("S-OPER-037-3", "a note", found=notes, expected="yes: 2 late")
    with Store() as store:
        cases.same(
            "S-OPER-037-4",
            '"3 codes without a match"',
            found=lambda: after(store),
            expected="the text in the summary, started 1 time",
        )
    broke = "failed: one.py broke off"
    for place in ("check_pull_request", "before_replace", "after_build"):
        cases.same(
            "S-OPER-037-5",
            f"error in one.py ({place})",
            found=lambda place=place: (
                f"{broke}: no such column"
                if "failed: " in (said := broken(place))
                and "one.py broke off: " in said
                and "no such column" in said
                and (place != "check_pull_request" or said.endswith(" 1"))
                else said
            ),
            expected="failed: one.py broke off: no such column",
        )
    cases.same(
        "S-OPER-037-5",
        "a file that cannot be imported",
        found=lambda: "one.py broke off" in (said := command({ONE: "import no_such_part\n" + good})) and said[-1],
        expected="1",
    )
    files = {f"warehouse/part_{number}/words.py": "def other():\n    raise ValueError\n" for number in range(3)}
    files |= {
        "ops/proof/sample.py": good,
        "ops/runs/find_rules.py": good,
        "warehouse/build_parts/places.py": AFTER,
        ".assembly/agreed/x.py": good,
        "portal/app/node_modules/y/z.py": good,
        "ops/words.py": "raise ValueError('imported without need')\n",
        "warehouse/inside.py": "class A:\n    def after_build(self):\n        return []\n",
        ONE: good,
        "catalog/rules/two.py": AFTER,
    }
    cases.same(
        "S-OPER-037-6",
        "10 files, 2 with a rule",
        found=lambda: command(files, "list"),
        expected=f"catalog/rules/two.py / {ONE} / 2 rules / 0",
    )
    cases.same(
        "S-OPER-037-6",
        "only the one of a pull request is started",
        found=lambda: command(files),
        expected=f"{ONE} / passed, 1 rule started / 0",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
