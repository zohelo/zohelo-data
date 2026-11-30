"""Read-only trial (reliability): the changed-only plan on production with main's rule and the branch's rule.

main's rule is reproduced by patching changed.never_written to "table does not exist". Reads catalog metadata
only (the same reads a scheduled build's plan makes); builds nothing, writes nothing. Deleted with the branch.
"""

from __future__ import annotations

import json

from ingestion.common.r2 import catalog
from ingestion.common.report import annotate
from warehouse import changed

KEYS = ("select", "waiting", "waiting_tests", "empty_blocks", "stalled", "full_refresh", "changed_blocks")


def summary(plan: dict) -> dict:
    return {k: plan[k] for k in KEYS}


def main() -> int:
    cat = catalog()
    meta = changed.manifest("prod")
    new = summary(changed.plan(cat, meta))
    branch_rule = changed.never_written
    changed.never_written = lambda state: state is None
    try:
        old = summary(changed.plan(cat, meta))
    finally:
        changed.never_written = branch_rule
    diff = {}
    for k in KEYS:
        a, b = old[k], new[k]
        if isinstance(a, dict):
            diff[k] = {"only_main": sorted(set(a) - set(b)), "only_branch": sorted(set(b) - set(a))}
        else:
            diff[k] = {"only_main": sorted(set(a) - set(b)), "only_branch": sorted(set(b) - set(a))}
    counts = {k: {"main": len(old[k]), "branch": len(new[k])} for k in KEYS}
    print("### counts " + json.dumps(counts), flush=True)
    print("### diff " + json.dumps(diff), flush=True)
    print("### branch waiting " + json.dumps(new["waiting"]), flush=True)
    print("### branch stalled " + json.dumps(new["stalled"]), flush=True)
    print("### main select " + json.dumps(old["select"]), flush=True)
    annotate("notice", "plan counts main vs branch", counts)
    annotate("notice", "plan differences", diff)
    annotate("notice", "branch waiting and stalled", {"waiting": new["waiting"], "stalled": new["stalled"]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
