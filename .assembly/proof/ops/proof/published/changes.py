"""Scenario check of PUBL-006: the account of changed values.

Written by the architect before the code. What is settled here:

- warehouse/publish_parts/changes.py has main(); steps.yaml gets, before the line of set.py,
      publish.changes: {run: "warehouse.publish_parts.changes:main", after: gold.publish}
- main() writes "changes.json" with set.part("changes"), in every run, also when nothing changed:
      {"version": 3, "changes": [{"kpi", "source", "area", "members", "period", "old", "new", "date", "reason"}]}
  checked against warehouse/published/schemas/v3/changes.schema.json. No time of the run stands in it, so the same lines
  give the same file and the same name.
- The lines are those of the file in the set before (set.read) and the records of
  warehouse.quality.corrections.records(since), where since is the newest date in that file, or "" when there is none.
  Fields and their values are taken over; reason is "corrected by the publisher" for "by": "publisher" and "corrected by
  us" for "we". A line that is there already with all its fields is not added again. The oldest date stands first;
  lines of one date keep their order.
"""

from __future__ import annotations

from collections.abc import Callable
import importlib
import json
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from ops.proof.cases import Cases
from ops.proof.parts import step
from ops.proof.publishing import Publishing, rules, value

PROVES = ["warehouse/publish_parts/changes.py", "warehouse/publish_parts/steps.yaml"]
ROOT = Path(__file__).resolve().parents[3]
STEPS = "warehouse/publish_parts/steps.yaml"
FILE = "changes.json"
VALUES = [value("unemployment_rate", "eurostat:UNE_RT_A:PC_ACT", "PL", "2025", 5.0)]


def record(new: float | None, date: str, by: str = "publisher", **other: Any) -> dict[str, Any]:
    """One record of a correction."""
    found = {"kpi": "unemployment_rate", "source": "eurostat", "area": "PL", "members": "", "period": "2026-10"}
    return found | {"old": 5.0, "new": new, "date": date, "by": by} | other


FIRST = record(5.1, "2026-12-26")
OURS = record(4.9, "2026-12-27", "we", members="sex=F")
GONE = record(None, "2026-12-27", area="TERC:02")
THREE = [FIRST, OURS, GONE]


class Records:
    """Stands in for warehouse/quality/corrections.py."""

    def __init__(self, *held: dict[str, Any]) -> None:
        self.held, self.asked = list(held), []  # type: ignore[var-annotated]

    def records(self, since: str = "") -> list[dict[str, Any]]:
        """The records from that day on, the oldest day first."""
        self.asked.append(since)
        return sorted((dict(row) for row in self.held if row["date"] >= since), key=lambda row: row["date"])


def in_sample(proof: Callable[[Publishing, Records, Callable[[], int]], Any]) -> Any:
    """Runs a proof; the third input is one publishing run without the first two forms: this step and the list."""
    held = Records(*THREE)
    with rules(records=held.records), Publishing(VALUES) as run:

        def publish() -> int:
            ended = importlib.import_module("warehouse.publish_parts.changes").main() or 0
            return ended or importlib.import_module("warehouse.publish_parts.set").main()

        return proof(run, held, publish)


def lines(run: Publishing) -> list[dict[str, Any]]:
    """The lines of the published file."""
    found = run.v3(FILE)
    schema = json.loads((ROOT / "warehouse/published/schemas/v3/changes.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(found, schema)
    return list(found["changes"])


def three(run: Publishing, _: Records, publish: Callable[[], int]) -> str:
    """The number of lines, when each holds what was recorded."""
    publish()
    by = {"publisher": "corrected by the publisher", "we": "corrected by us"}
    expected = [{k: v for k, v in row.items() if k != "by"} | {"reason": by[row["by"]]} for row in THREE]
    found = lines(run)
    return f"{len(found)} lines" if found == expected else str(found)


def without(field: str) -> Callable[..., str]:
    """Does the schema notice a line without this field?"""

    def proof(run: Publishing, _: Records, publish: Callable[[], int]) -> str:
        publish()
        found = run.v3(FILE)
        del found["changes"][0][field]
        path = ROOT / "warehouse/published/schemas/v3/changes.schema.json"
        try:
            jsonschema.validate(found, json.loads(path.read_text(encoding="utf-8")))
        except jsonschema.ValidationError:
            return "refused"
        return "taken"

    return proof


def name(run: Publishing) -> str:
    """The name made from the content."""
    return next((e["name"] for e in run.json("06_published/v3/set.json")["files"] if e["file"] == FILE), "not there")


def quiet(run: Publishing, held: Records, publish: Callable[[], int]) -> str:
    """A second run without a correction."""
    publish()
    before = name(run)
    held.held.clear()
    publish()
    return "unchanged" if name(run) == before != "not there" else f"{before}, then {name(run)}"


def none_ever(run: Publishing, held: Records, publish: Callable[[], int]) -> str:
    """The first run without any correction."""
    held.held.clear()
    publish()
    return f"{len(lines(run))} lines"


def repeated(run: Publishing, held: Records, publish: Callable[[], int]) -> str:
    """The same correction twice in the records, in two runs."""
    held.held[:] = [FIRST, FIRST]
    publish()
    publish()
    found = lines(run)
    return f"{len(found)} line" if held.asked[-1] == FIRST["date"] else f"asked since {held.asked}"


def added(run: Publishing, held: Records, publish: Callable[[], int]) -> list[tuple[Any, str]]:
    """Two more corrections in later runs, one of the same value and one of the day that is there already."""
    publish()
    held.held[:] = [OURS, record(5.2, "2026-12-27", old=5.1)]
    publish()
    held.held[:] = [record(5.3, "2026-12-28", old=5.2)]
    publish()
    return [(line["new"], line["date"]) for line in lines(run)]


def pipeline() -> dict[str, str]:
    """One run of the pipeline."""
    held = Records(*THREE)
    with rules(records=held.records), Publishing(VALUES) as run:
        ended = run.start()
        found = lines(run)
        text = "found in the set" if (ended, len(found)) == (0, 3) else f"{ended}, {found}"
        return {"set": text, "list": run.in_set(FILE)}


def order() -> str:
    """The new step stands before the list of the set."""
    names = list(yaml.safe_load((ROOT / STEPS).read_text(encoding="utf-8")))
    return "before set.py" if "publish.changes" in names and names[-1] == "publish.set" else str(names)


def main() -> int:
    """All cases."""
    cases = Cases()
    one, two, three_, four, five = (f"S-PUBL-006-{number}" for number in range(1, 6))
    cases.same(one, "3 corrections", found=lambda: in_sample(three), expected="3 lines")
    for field in ("old", "new", "date", "reason"):
        cases.same(
            one, f"a line without {field}", found=lambda field=field: in_sample(without(field)), expected="refused"
        )
    cases.same(two, "0", found=lambda: in_sample(quiet), expected="unchanged")
    cases.same(two, "never a correction", found=lambda: in_sample(none_ever), expected="0 lines")
    cases.same(three_, "same run repeated", found=lambda: in_sample(repeated), expected="1 line")
    cases.same(
        three_,
        "later corrections",
        found=lambda: in_sample(added),
        expected=[
            (5.1, "2026-12-26"),
            (4.9, "2026-12-27"),
            (None, "2026-12-27"),
            (5.2, "2026-12-27"),
            (5.3, "2026-12-28"),
        ],
    )
    try:
        found = pipeline()
    except (Exception, SystemExit) as fault:
        found = dict.fromkeys(("set", "list"), f"{type(fault).__name__}: {fault}"[:300])
    cases.same(four, "1 run", found=found["set"], expected="found in the set")
    cases.same(five, "gold.publish", found=found["list"], expected="named in v3/set.json")
    with rules():
        cases.same(
            five,
            "the line of the step",
            found=lambda: step(STEPS, "publish.changes"),
            expected="warehouse.publish_parts.changes:main, after: gold.publish",
        )
    cases.same(five, "its place", found=order, expected="before set.py")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
