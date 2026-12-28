"""Scenario check of QUAL-010: the count of active members of the Sejm looks at term 10 only.

Written by the architect before the change. CLEAN-009 brings the members of the closed term 9 into silver.sejm_mps; most
of them are marked active there too, so a count over all rows would stop every build. The check runs the SQL of the data
test on made-up rows; it relies on `ref('sejm_mps')` as the only table it reads and on the column term, a number.
"""

from __future__ import annotations

from pathlib import Path
import re

import duckdb

from ops.proof.cases import Cases

PROVES = ["warehouse/tests/sejm_mps_complete.sql"]
ROOT = Path(__file__).resolve().parents[3]


def faults(now: int, before: int = 0) -> str:
    """What the data test says about so many active members in term 10 and in term 9."""
    text = (ROOT / PROVES[0]).read_text(encoding="utf-8")
    sql = re.sub(r"\{\{\s*ref\('sejm_mps'\)\s*\}\}", "members", text)
    con = duckdb.connect()
    con.execute("create table members (term integer, mp_id integer, is_active boolean)")
    for term, count in ((10, now), (9, before)):
        con.execute(f"insert into members select {term}, n, n <= {count} from range(1, {count + 21}) as t(n)")
    return "passes" if not con.execute(sql).fetchall() else "fails"


def main() -> int:
    """All scenarios of QUAL-010."""
    cases = Cases()
    one, two = "S-QUAL-010-1", "S-QUAL-010-2"
    cases.same(one, "460 in term 10 and 459 in term 9", found=lambda: faults(460, 459), expected="passes")
    cases.same(one, "without term 9", found=lambda: faults(460), expected="passes")
    cases.same(two, "430 in term 10 and 459 in term 9", found=lambda: faults(430, 459), expected="fails")
    cases.same(two, "430 in term 10 and 20 in term 9", found=lambda: faults(430, 20), expected="fails")
    cases.same(two, "461 in term 10", found=lambda: faults(461), expected="fails")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
