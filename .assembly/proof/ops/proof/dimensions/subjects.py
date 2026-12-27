"""Scenario check of DIM-023: the list of subjects has four more kinds of events.

Written by the architect before the code. The list warehouse/seeds/subject_area.csv is finished. The rows of before are
kept in ops/proof/samples/dimensions/subject_area_before.csv.
"""

from __future__ import annotations

import csv
import io

from ops.proof.cases import Cases
from ops.proof.store import ROOT, sample

PROVES = ["warehouse/seeds/subject_area.csv"]
NEW = {
    "supervision_decision": ("Supervision decisions", "Decyzje organów nadzoru"),
    "supervision_warning": ("Supervision warnings", "Ostrzeżenia organów nadzoru"),
    "election_result": ("Election results", "Wyniki wyborów"),
    "data_release": ("Data releases", "Publikacje danych"),
}


def rows() -> dict[str, dict[str, str]]:
    text = (ROOT / PROVES[0]).read_text(encoding="utf-8")
    return {row["subject_area"]: row for row in csv.DictReader(io.StringIO(text))}


def new_rows() -> str:
    found = [rows()[name] for name in NEW if name in rows()]
    kinds = sorted({row["kind"] for row in found})
    return f"{len(found)} rows, kind {', '.join(kinds)}"


def names() -> dict[str, tuple[str, str]]:
    return {name: (row["name_en"], row["name_pl"]) for name, row in rows().items() if name in NEW}


def order() -> str:
    """A subject stands once and has a place of its own at the end of the list."""
    text = (ROOT / PROVES[0]).read_text(encoding="utf-8")
    lines = list(csv.DictReader(io.StringIO(text)))
    return (
        f"{len(lines)} rows, places {'1 to 24' if [int(r['sort']) for r in lines] == list(range(1, 25)) else 'wrong'}"
    )


def differences() -> str:
    """The rows of before in the list of today; a list without the new rows is not finished."""
    before = list(csv.DictReader(io.StringIO(sample("dimensions", "subject_area_before.csv").decode("utf-8"))))
    today = rows()
    changed = [row["subject_area"] for row in before if today.get(row["subject_area"]) != row]
    return f"{len(changed)} differences, {len(today) - len(before)} rows more"


def main() -> int:
    cases = Cases()
    cases.same("S-DIM-023-1", "the four subjects", found=new_rows, expected="4 rows, kind event")
    cases.same("S-DIM-023-1", "their names", found=names, expected=NEW)
    cases.same("S-DIM-023-1", "their places in the list", found=order, expected="24 rows, places 1 to 24")
    cases.same("S-DIM-023-2", "the rows of before", found=differences, expected="0 differences, 4 rows more")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
