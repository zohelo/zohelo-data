"""Gold P1 PR 3: run the data test kpi_value_range on production Gold (read-only: a dbt test only selects, and
store_failures is off); deleted before the merge. Annotates its status, failures and the first failing rows."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys


def main() -> int:
    from ingestion.common.report import annotate

    project = Path("warehouse")
    cmd = ["dbt", "test", "--select", "kpi_value_range", "--target", "prod", "--profiles-dir", ".", "--store-failures"]
    cmd = cmd[:-1]  # never store failures: nothing is written to the catalog
    done = subprocess.run(cmd, cwd=project, capture_output=True, text=True, check=False)
    print(done.stdout[-8000:], done.stderr[-4000:])
    results = json.loads((project / "target" / "run_results.json").read_text())["results"]
    summary = [
        {
            "node": r["unique_id"],
            "status": r["status"],
            "failures": r.get("failures"),
            "seconds": r.get("execution_time"),
        }
        for r in results
    ]
    level = "notice" if done.returncode == 0 else "error"
    annotate(level, "p1_value_range: kpi_value_range", {"returncode": done.returncode, "results": summary})
    if done.returncode:  # the failing rows, through the compiled SQL
        compiled = next((project / "target" / "compiled").rglob("kpi_value_range.sql"), None)
        if compiled:
            probe = subprocess.run(
                [
                    "dbt",
                    "show",
                    "--inline",
                    compiled.read_text(),
                    "--target",
                    "prod",
                    "--profiles-dir",
                    ".",
                    "--limit",
                    "40",
                ],
                cwd=project,
                capture_output=True,
                text=True,
                check=False,
            )
            annotate("error", "p1_value_range: failing rows", probe.stdout[-6000:])
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
