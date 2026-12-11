"""Read-only (#3687): commits of the Eurostat Gold runs, from production gold.eurostat_measures and _series.

Each commit() of the per-block writer adds the built blocks' files to every table in one snapshot, so the live files
of a table that share a data sequence number came from one commit. Newest first: the first <run2> files are run 2's
(Pipeline run 48664042254), the next <run1> files run 1's (job 149293247796). Prints every group to the log and a
notice with commits and blocks per commit for each run. Reads only. Deleted before merge.
python -m dev.p4c_commits <run2 built> [run1 built]
"""

from __future__ import annotations

from collections import Counter
import json
import sys

from ingestion.common import bronze_files as bf
from ingestion.common.r2 import catalog


def note(title: str, data) -> None:
    text = json.dumps(data, default=str, separators=(",", ":"))
    print(f"=== {title}: {text}", flush=True)
    text = text[:3880].replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::notice title={title}::{text}", flush=True)


def groups(cat, name: str) -> list[tuple[int, int]]:
    """(data sequence number, live files) of the table, newest first."""
    table = bf.retry(lambda: cat.load_table(("gold", name)), "load_table")
    entries = table.inspect.entries()
    status = entries.column("status").to_pylist()
    sequence = entries.column("sequence_number").to_pylist()
    counted = Counter(s for st, s in zip(status, sequence, strict=True) if st != 2)
    return sorted(counted.items(), reverse=True)


def split(found: list[tuple[int, int]], sizes: list[int]) -> list[dict]:
    out, i = [], 0
    for size in sizes:
        taken, commits, per = 0, 0, []
        while i < len(found) and taken < size:
            taken += found[i][1]
            per.append(found[i][1])
            commits += 1
            i += 1
        per_sorted = sorted(per)
        out.append(
            {
                "files": taken,
                "commits": commits,
                "seq": [found[i - commits][0], found[i - 1][0]] if commits else [],
                "blocks_per_commit": {
                    "min": per_sorted[0] if per else 0,
                    "median": per_sorted[len(per) // 2] if per else 0,
                    "max": per_sorted[-1] if per else 0,
                    "single": sum(1 for p in per if p == 1),
                },
            }
        )
    return out


def main(argv: list[str]) -> int:
    run2 = int(argv[0])
    run1 = int(argv[1]) if len(argv) > 1 else 813
    cat = catalog()
    result = {}
    for name in ("eurostat_measures", "eurostat_series"):
        found = groups(cat, name)
        print(json.dumps({"table": name, "groups": len(found), "newest": found[:600]}), flush=True)
        result[name] = dict(zip(("run2", "run1"), split(found, [run2, run1]), strict=True))
        result[name]["groups_total"] = len(found)
    note("p4c commits per run (newest files first)", result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
