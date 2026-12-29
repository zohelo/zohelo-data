"""Scenario check of KITS-002: earlier values from the Archive.

Written by the architect before the code. The names stand in .assembly/agreed/warehouse/first_values/fill.py. The
storage
of files stands in memory: files of Eurostat with the receipts that stay in Landing. What the program writes goes
through keep.held and keep.write, which note the rows here instead of the table.
"""

from __future__ import annotations

from contextlib import redirect_stdout
import gzip
from hashlib import sha256
import importlib
import io
import json
from typing import Any
from unittest import mock

from ops.proof.bucket import Bucket, bucket
from ops.proof.cases import Cases

PROVES = ["warehouse/first_values/fill.py"]
CODE = "eurostat:NAMQ_10_GDP:CLV_PCH_SM:B1GQ"
HEAD = "freq,unit,s_adj,na_item,geo\\TIME_PERIOD\t2026-Q2 \t2026-Q3 \n"


def original(value: str) -> bytes:
    """A file of Eurostat with this value for the third quarter, and rows that must not be taken for it."""
    others = "Q,CLV_PCH_PRE,SCA,B1GQ,PL\t0.1 \t0.2 \nQ,CLV_PCH_SM,SCA,B1GQ,DE\t0.3 \t0.4 \n"
    text = f"{HEAD}{others}Q,CLV_PCH_SM,SCA,B1GQ,PL\t: \t{value} \nQ,CLV_PCH_SM,NSA,B1GQ,PL\t9.8 \t9.9 \n"
    return gzip.compress(text.encode(), mtime=0)


def land(files: Bucket, day: str, body: bytes, *, present: bool = False, broken: bool = False) -> None:
    """A file that came on this day: its receipt, and the file in the Archive or still in Landing."""
    stem = f"01_landing/eurostat/snapshot/data/namq_10_gdp/{day}T060000Z__{day}T060000Z"
    digest = sha256(body).hexdigest()
    about = {"sha256": digest, "size_bytes": len(body), "object": {"key": f"{stem}.tsv.gz"}}
    files.put("landing", f"{stem}.receipt.json", json.dumps(about).encode())
    place = f"{stem}.tsv.gz" if present else f"05_archive/eurostat/raw/{digest}.bin"
    files.put("landing", place, body[:40] if broken else body, size=len(body))


class Kept:
    """The table of first published values, in memory."""

    def __init__(self, rows: list[dict[str, Any]] | None = None) -> None:
        self.rows = rows or []

    def write(self, added: list[dict[str, Any]], closed: list[dict[str, Any]]) -> None:
        """As keep.write."""
        if closed:
            raise ValueError("a kept row was changed")
        self.rows += added

    def words(self) -> str:
        """The rows of the third quarter."""
        rows = sorted(self.rows, key=lambda row: row["seen"])
        if {(row["series"], row["area"], row["period"]) for row in rows} - {(CODE, "PL", "2026-Q3")}:
            return f"other rows: {rows}"
        parts = [f"{row['value']} seen {row['seen']}, replaced {row['replaced'] or 'empty'}" for row in rows]
        return "; ".join(parts)


def run(files: Bucket, kept: Kept) -> dict[str, Any]:
    """The program, and the notice at its end."""
    keep = importlib.import_module("warehouse.first_values.keep")
    fill = importlib.import_module("warehouse.first_values.fill")
    line = {"source": "eurostat", "code": CODE, "reason": "r", "row": ["Q", "CLV_PCH_SM", "B1GQ", "SCA"]}
    other = {"source": "nbp_monetary", "code": "nbp_monetary:monetary:mln_pln:m3", "reason": "r"}
    printed = io.StringIO()
    with (
        mock.patch.multiple(keep, series=lambda *_: [line, other], held=lambda: list(kept.rows), write=kept.write),
        mock.patch.dict("os.environ", {"GITHUB_ACTIONS": ""}),
        redirect_stdout(printed),
    ):
        if fill.main():
            raise ValueError("the program failed")
    (notice,) = [line for line in printed.getvalue().splitlines() if "first values filled: " in line]
    return dict(json.loads(notice.partition("first values filled: ")[2]))


def three(kept: Kept, *, broken: bool = False, runs: int = 1, fresh: bool = False) -> dict[str, Any]:
    """Three files, of 1 October, 1 November and 1 December."""
    with bucket() as files:
        land(files, "20261001", original("3.7 p"))
        land(files, "20261101", original("3.7"), broken=broken)
        land(files, "20261201", original("3.8"), present=fresh)
        return [run(files, kept) for _ in range(runs)][-1]


def main() -> int:
    """All scenarios of KITS-002."""
    cases = Cases()
    one, two, last = (f"S-KITS-002-{number}" for number in range(1, 4))

    def rows(kept: Kept, **how: Any) -> str:
        three(kept, **how)
        return kept.words()

    both = "3.7 seen 2026-10-01, replaced 2026-12-01; 3.8 seen 2026-12-01, replaced empty"
    cases.same(one, "3.7 seen 1 Oct, replaced 1 Dec; 3.8 seen 1 Dec", found=lambda: rows(Kept()), expected=both)
    cases.same(one, "one file is still in Landing", found=lambda: rows(Kept(), fresh=True), expected=both)
    row = {"series": CODE, "area": "PL", "period": "2026-Q3", "value": 3.8, "seen": "2026-12-20", "replaced": ""}

    def before(value: float) -> str:
        return rows(Kept([row | {"value": value, "raw_sha256": "x"}]))

    until = "3.7 seen 2026-10-01, replaced 2026-12-20; 3.8 seen 2026-12-20, replaced empty"
    cases.same(one, "3.8 is kept already", found=lambda: before(3.8), expected=until)
    more = both.replace("empty", "2026-12-20") + "; 3.9 seen 2026-12-20, replaced empty"
    cases.same(one, "3.9 is kept already", found=lambda: before(3.9), expected=more)
    none = ["nbp_monetary"]
    cases.same(one, "sources that it cannot read", found=lambda: three(Kept())["no reader"], expected=none)
    again = lambda: f"{three(Kept(), runs=2)['added']} rows"  # noqa: E731
    cases.same(two, "second run", found=again, expected="0 rows")
    cases.same(two, "the rows after it", found=lambda: rows(Kept(), runs=2), expected=both)

    def unreadable() -> str:
        done = three(Kept(), broken=True)
        named = [key for key in done["unreadable"] if "namq_10_gdp" in key or "05_archive/eurostat" in key]
        return f"{done['files']} used, {len(named)} named"

    cases.same(last, "1 of 3 unreadable", found=unreadable, expected="2 used, 1 named")
    cases.same(last, "the rows of the others", found=lambda: rows(Kept(), broken=True), expected=both)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
