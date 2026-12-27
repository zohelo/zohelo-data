"""Scenario check of SRC-003: waiting for others and ended sources have a state of their own.

Written by the architect before the code. It runs the program that works out the stage of every source on a small
register, with made-up runs and an object store in the memory. What it relies on:

    an entry of the register   may have on its first level "waits_for: <what>" with "since: <day>", or "ended: <day>"
    ingestion/common/register.py   states(entries) -> list[dict], one for each approved entry with such a line:
        {"source": "irena_stat", "state": "waiting", "for": "permission", "since": "2026-12-22",
         "reason": "waits for permission since 22 Dec 2026"}
        {"source": "x", "state": "ended", "for": "", "since": "2026-06-30", "reason": "ended on 30 Jun 2026"}
        `source` is the "source_system" of the entry. A line waits_for without since is refused by
        "python -m ingestion.common.register --check": "refused: <id>: since"
    ops/source_status.py       main(["--runs"]) keeps this list as {"sources": [...]} in _control/state/waiting.json in
                               the bucket of the lakehouse. Its table keeps the stage that the declaration gives; the
                               evidence of such an entry is its reason. Below the counts it prints
                                   failed: <sources whose newest run failed, without those that wait or ended>
                                   KPIs late: <n>
                               where n counts the entries "late" of _control/state/late.json (QUAL-003, a list with
                               "source" and "state") without the sources that wait or ended
"""

from __future__ import annotations

import contextlib
from datetime import date
import io
import json
from pathlib import Path
import tempfile
from typing import Any
from unittest import mock

import yaml

from ops.proof.cases import Cases
from ops.proof.memory import Memory

PROVES = ["ingestion/common/register.py", "ops/source_status.py"]
FILE = "_control/state/waiting.json"
WAITS = {"waits_for": "permission", "since": date(2026, 12, 22)}
ENDED = {"ended": date(2026, 6, 30)}


def entry(source: str, **more: Any) -> dict[str, Any]:
    """One approved entry of the register."""
    common = {"status": "approved", "releases": "yearly", "longest_silence_days": 400}
    return {"id": source.replace("_", "-").upper(), "source_system": source, **common, **more}


def status(entries: list[dict[str, Any]], failed: tuple[str, ...] = (), late: tuple[str, ...] = ()) -> tuple[Any, str]:
    """The kept list and what the program prints."""
    from ops import source_status

    lists = [{"source": s, "dataset": "", "state": "late"} for s in late]
    store = Memory({"_control/state/late.json": lists} if lists else {})
    names = [str(e["source_system"]) for e in entries]
    runs = {n: {"conclusion": "failure" if n in failed else "success", "html_url": f"https://run/{n}"} for n in names}
    printed = io.StringIO()
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for part in ("register", "sources"):
            (root / "ingestion" / part).mkdir(parents=True)
        for item in entries:
            path = root / "ingestion/register" / f"{item['id'].lower()}.yaml"
            path.write_text(yaml.safe_dump(item), encoding="utf-8")
            tables = {"bronze": ["bronze.a"], "silver": ["silver.a"], "gold": ["gold.a"]}
            settings = yaml.safe_dump({"source_system": item["source_system"], **tables})
            (root / "ingestion/sources" / f"{item['source_system']}.yaml").write_text(settings, encoding="utf-8")
        with (
            store,
            mock.patch.object(source_status, "ROOT", root),
            mock.patch.object(source_status, "last_runs", lambda *_: runs),
            contextlib.redirect_stdout(printed),
        ):
            source_status.main(["--runs"])
    kept = store.json(FILE)
    return kept["sources"] if isinstance(kept, dict) else kept, printed.getvalue()


def waiting() -> str:
    """A source that waits for a permission."""
    kept, _ = status([entry("irena_stat", **WAITS), entry("nbp")])
    if len(kept) != 1 or kept[0]["source"] != "irena_stat" or kept[0]["since"] != "2026-12-22":
        return json.dumps(kept)
    return f'state "{kept[0]["state"]}", for "{kept[0]["for"]}"'


def words(source: str, **more: Any) -> str:
    """What the kept list and the line of the table say about a source whose newest run failed."""
    kept, printed = status([entry(source, **more)], failed=(source,))
    line = next(line for line in printed.splitlines() if line.startswith(f"| {source.replace('_', '-').upper()} |"))
    return f"{kept[0]['reason']} | {line.split(' | ')[-1].strip(' |')}"


def ended() -> str:
    """A source that ended and is silent since then."""
    kept, printed = status([entry("old_list", **ENDED)], failed=("old_list",), late=("old_list", "old_list"))
    return f'state "{kept[0]["state"]}", {line_of(printed, "KPIs late")}'


def stage() -> str:
    """The data of an ended source stays: its stage does not fall back because no run follows."""
    _, printed = status([entry("old_list", **ENDED)], failed=("old_list",))
    return next(line for line in printed.splitlines() if "old_list" in line).split(" | ")[2]


def line_of(printed: str, name: str) -> str:
    """The line with this name."""
    return next((line.strip() for line in printed.splitlines() if line.startswith(f"{name}:")), f"no line {name}")


def failures() -> str:
    """Three sources failed, one waits and one ended; the runs of the last two failed as well."""
    names = ("a", "b", "c")
    entries = [entry("irena_stat", **WAITS), entry("old_list", **ENDED), *[entry(n) for n in (*names, "good")]]
    return line_of(status(entries, failed=("irena_stat", "old_list", *names))[1], "failed")


def late() -> str:
    """A late source that neither waits nor ended counts."""
    entries = [entry("irena_stat", **WAITS), entry("nbp")]
    return line_of(status(entries, late=("nbp", "irena_stat"))[1], "KPIs late")


def refused(**more: Any) -> str:
    """What the check of the register says."""
    from ingestion.common import register

    printed = io.StringIO()
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / register.FOLDER).mkdir(parents=True)
        path = Path(folder) / register.FOLDER / "irena-stat.yaml"
        path.write_text(yaml.safe_dump(entry("irena_stat", **more)), encoding="utf-8")
        with contextlib.redirect_stdout(printed):
            code = register.main(["--check", "--root", folder])
    return f"{code}, {printed.getvalue().splitlines()[0]}"


def main() -> int:
    """All scenarios of SRC-003."""
    cases = Cases()
    since = "waits for permission since 22 Dec 2026"
    cases.same("S-SRC-003-1", "irena_stat", found=waiting, expected='state "waiting", for "permission"')
    cases.same("S-SRC-003-1", "its words", found=lambda: words("irena_stat", **WAITS), expected=f"{since} | {since}")
    cases.same("S-SRC-003-1", "nothing waits", found=lambda: status([entry("nbp")])[0], expected=[])
    cases.same(
        "S-SRC-003-1",
        "waits_for without a day",
        found=lambda: refused(waits_for="permission"),
        expected="1, refused: IRENA-STAT: since",
    )
    cases.same(
        "S-SRC-003-1", "with its day", found=lambda: refused(**WAITS), expected="0, 1 approved entries, 0 refused"
    )
    cases.same("S-SRC-003-2", "ended 2026-06-30", found=ended, expected='state "ended", KPIs late: 0')
    over = "ended on 30 Jun 2026"
    cases.same("S-SRC-003-2", "its words", found=lambda: words("old_list", **ENDED), expected=f"{over} | {over}")
    cases.same("S-SRC-003-2", "its data stays", found=stage, expected="gold")
    cases.same("S-SRC-003-2", "another source is late", found=late, expected="KPIs late: 1")
    cases.same("S-SRC-003-3", "3 failed, 1 waiting", found=failures, expected="failed: 3")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
