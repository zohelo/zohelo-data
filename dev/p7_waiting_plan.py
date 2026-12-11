"""P4 PR 7 rework Dev trial (#3691, review 7616205857), read-only. Deleted before merge.

1. changed.py plan on production with this branch: waiting, empty_blocks, stalled, full_refresh, code changed, and
   waiting_tests; for the Gold gates that read every block through poc_observations(): held back or not (this
   branch's waiting_tests against main's rule) and whether dbt's eager selection picks them in this build.
2. The gates compiled as the changed-only build compiles them (var waiting_blocks = the plan's empty_blocks,
   catalogue attached READ_ONLY) and run read-only: rows and seconds each; plus build-stage rows by frequency.

Nothing is written to R2 (no scratch needed); dbt only parses and compiles.
python -m dev.p7_waiting_plan
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
WH = ROOT / "warehouse"
DEV = ROOT / "dev" / "p7_waiting"
GATES = (
    "fact_grain",
    "fact_grain_semiannual",
    "kpi_value_range",
    "kpi_geography_unmatched",
    "dim_series_measure_frequencies",
    "fact_keys",
    "breakdown_text_repeated_dimension",
)
NO_CREATE_SCHEMA = WH / "macros" / "zz_p7_trial_no_create_schema.sql"


def note(title: str, data, level: str = "notice") -> None:
    text = json.dumps(data, separators=(",", ":"), default=str, ensure_ascii=False)
    print(f"=== {title}\n{text}", flush=True)
    for i in range(0, max(len(text), 1), 3800):
        chunk = text[i : i + 3800].replace("%", "%25").replace("\n", "%0A")
        print(f"::{level} title={title}{'' if i == 0 else f' ({i // 3800 + 1})'}::{chunk}", flush=True)


def main_rule(meta: dict, waiting: list[str]) -> dict[str, str]:
    """main's waiting_tests (before this rework): any test with a waiting parent."""
    names = set(waiting)
    held = {u for u, n in meta["nodes"].items() if n.get("resource_type") == "model" and n["name"] in names}
    return {
        u: n["name"]
        for u, n in meta["nodes"].items()
        if n.get("resource_type") == "test" and held & set(n.get("depends_on", {}).get("nodes", []))
    }


def plan_check(cat) -> tuple[dict, dict]:
    from warehouse import changed

    meta = changed.manifest("prod")
    t0 = time.time()
    plan = changed.plan(cat, meta)
    kinds: dict[str, int] = {}
    for reason in plan["reasons"].values():
        kinds[reason.split(":")[0]] = kinds.get(reason.split(":")[0], 0) + 1
    names = {n["name"]: u for u, n in meta["nodes"].items() if n.get("resource_type") == "test"}
    selected = {
        u
        for u, n in meta["nodes"].items()
        if n.get("resource_type") in ("model", "seed") and n["name"] in set(plan["select"])
    }
    old = set(main_rule(meta, plan["waiting"]).values())
    gates = {}
    for gate in GATES:
        parents = set(meta["nodes"][names[gate]]["depends_on"]["nodes"])
        gates[gate] = {
            "left_out_branch": gate in plan["waiting_tests"],
            "left_out_main_rule": gate in old,
            "parents": len(parents),
            "eager_selected": bool(parents & selected),
        }
    out = {
        "plan_seconds": round(time.time() - t0),
        "selected": len(plan["select"]),
        "why": kinds,
        "code_changed": sorted(n for n, r in plan["reasons"].items() if r.startswith("code changed")),
        "full_refresh": plan["full_refresh"],
        "waiting": plan["waiting"],
        "empty_blocks": plan["empty_blocks"],
        "stalled": plan["stalled"],
        "waiting_tests_branch": len(plan["waiting_tests"]),
        "waiting_tests_main_rule": len(old),
        "left_out_by_main_rule_only": sorted(old - set(plan["waiting_tests"])),
        "left_out_by_branch_only": sorted(set(plan["waiting_tests"]) - old),
        "gates": gates,
    }
    return out, plan


def read_only_profiles() -> str:
    import yaml

    spec = yaml.safe_load((WH / "profiles.yml").read_text())
    for attachment in spec["zohelo"]["outputs"]["prod"]["attach"]:
        attachment["read_only"] = True
    folder = Path("/tmp/p7w_profiles")
    folder.mkdir(exist_ok=True)
    (folder / "profiles.yml").write_text(yaml.safe_dump(spec, sort_keys=False))
    return str(folder)


def compile_tests(variables: dict) -> dict[str, str]:
    copied = []
    for path in sorted(DEV.glob("*.sql")):
        target = WH / "tests" / path.name
        shutil.copy(path, target)
        copied.append(target)
    names = [*GATES, *(p.stem for p in copied)]
    NO_CREATE_SCHEMA.write_text("{% macro duckdb__create_schema(relation) -%}{%- endmacro %}\n")
    try:
        cmd = [
            "dbt",
            "compile",
            "--select",
            *names,
            "--vars",
            json.dumps(variables),
            "--profiles-dir",
            read_only_profiles(),
            "--target",
            "prod",
            "--no-partial-parse",
        ]
        proc = subprocess.run(cmd, cwd=WH, capture_output=True, text=True, env={**os.environ, "DO_NOT_TRACK": "1"})
        print(f"$ {' '.join(cmd)}\n{(proc.stdout + proc.stderr)[-4000:]}", flush=True)
    finally:
        NO_CREATE_SCHEMA.unlink(missing_ok=True)
        for path in copied:
            path.unlink(missing_ok=True)
    if proc.returncode:
        raise RuntimeError("dbt compile failed")
    compiled = WH / "target" / "compiled" / "zohelo" / "tests"
    return {name: (compiled / f"{name}.sql").read_text() for name in names}


def tests_check(plan: dict) -> dict:
    from ops import gold_keys

    variables = {"changed_blocks": plan["changed_blocks"]}
    if plan["empty_blocks"]:
        variables["waiting_blocks"] = plan["empty_blocks"]
    if plan["waiting"]:
        variables["waiting_models"] = plan["waiting"]
    sqls = compile_tests(variables)
    con = gold_keys.connect()
    con.execute("SET memory_limit = '10GB'")
    con.execute(f"SET temp_directory = '{os.environ['DUCKDB_TEMP_DIRECTORY']}'")
    out: dict = {"vars": variables}
    try:
        for name in GATES:
            sql = sqls[name]
            t0 = time.time()
            rows = con.execute(f"select count(*) from ({sql.rstrip().rstrip(';')}) as t").fetchone()[0]
            out[name] = {
                "rows": rows,
                "seconds": round(time.time() - t0, 1),
                "reads_senat": "build_senat" in sql,
            }
            note(f"p7w gate {name}", out[name])
        out["frequencies"] = con.execute(sqls["zz_p7_frequencies"]).fetchall()
    finally:
        con.close()
    return out


def main(argv: list[str]) -> int:
    tmp = "/mnt/duckdb_tmp"
    subprocess.run(["sudo", "mkdir", "-p", tmp], check=False)
    subprocess.run(["sudo", "chown", str(os.getuid()), tmp], check=False)
    os.environ["DUCKDB_TEMP_DIRECTORY"] = tmp if Path(tmp).is_dir() and os.access(tmp, os.W_OK) else "/tmp/duckdb_tmp"
    from ingestion.common.r2 import catalog

    status = 0
    try:
        summary, plan = plan_check(catalog())
        note("p7w changed plan (prod, read-only)", summary)
        note("p7w gates compiled and run (read-only)", tests_check(plan))
    except Exception as exc:  # report and fail the run
        note("p7w error", {"error": f"{type(exc).__name__}: {str(exc)[:1500]}"}, level="error")
        status = 1
    finally:
        shutil.rmtree("/tmp/p7w_profiles", ignore_errors=True)
    return status


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
