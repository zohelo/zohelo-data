"""Dev check for #3633 after PR 2's full build (read only; deleted before merge): every table declared in gold_stage
against its old copy in gold (row counts; EXCEPT ALL both ways for map_geography and the two snapshot-history
tables), and gold_stage.grain_check empty."""

from __future__ import annotations

import json
import os
from pathlib import Path

from ingestion.common.report import annotate
from ops.gold_keys import connect
from warehouse import declared

OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "."))
EXACT = ("map_geography", "build_gleif", "build_mf_biala_lista")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    con = connect()
    names = sorted({n.split(".", 1)[1] for n in declared.gold() if n.startswith("gold_stage.")})
    counts, problems = {}, []
    for name in names:
        try:
            new = con.execute(f"select count(*) from r2.gold_stage.{name}").fetchone()[0]
        except Exception as exc:
            try:
                old = con.execute(f"select count(*) from r2.gold.{name}").fetchone()[0]
            except Exception:
                old = "missing"
            problems.append(f"{name}: gold_stage missing ({type(exc).__name__}); gold: {old}")
            continue
        try:
            old = con.execute(f"select count(*) from r2.gold.{name}").fetchone()[0]
        except Exception:
            old = None
        counts[name] = [new, old]
        if old is not None and new != old:
            problems.append(f"{name}: rows {new} in gold_stage, {old} in gold")
    for name in EXACT:
        diff = "select count(*) from (select * from {} except all select * from {})"
        a = con.execute(diff.format(f"r2.gold_stage.{name}", f"r2.gold.{name}")).fetchone()[0]
        b = con.execute(diff.format(f"r2.gold.{name}", f"r2.gold_stage.{name}")).fetchone()[0]
        if a or b:
            problems.append(f"{name}: {a} rows only in gold_stage, {b} only in gold")
    grain = con.execute("select count(*) from r2.gold_stage.grain_check").fetchone()[0]
    report_grain = con.execute("select * from r2.gold_stage.grain_check limit 10").fetchall()
    old_grain = con.execute("select count(*) from r2.gold.grain_check").fetchone()[0]
    if grain:
        problems.append(f"grain_check: {grain} rows")
    report = {
        "tables": len(names),
        "compared": len(counts),
        "grain_check": grain,
        "grain_rows": [r[:4] for r in report_grain],
        "grain_check_old": old_grain,
        "problems": problems,
    }
    (OUT / "p2_stage_check.json").write_text(json.dumps({**report, "counts": counts}, indent=1, default=str))
    annotate("error" if problems else "notice", "p2 stage check", json.loads(json.dumps(report, default=str)))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
