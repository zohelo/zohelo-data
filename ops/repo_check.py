#!/usr/bin/env python3
"""Check a change against the [auto] rules of docs/quality.md (no credentials needed).

The `check` job runs this on every pull request; anyone can run it locally before
pushing. Each check prints its findings; the exit code is 1 when any check fails.
dbt parse and the secret scan run as their own steps of the job; the offline dbt compile
(ops/dbt_compile.py) runs here.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys

import yaml

from ops.checks.briefs import brief_change as brief_change
from ops.checks.briefs import brief_change_unit as brief_change_unit
from ops.checks.briefs import brief_extreme as brief_extreme
from ops.checks.briefs import period_ordinal as period_ordinal
from ops.checks.gold import full_rebuild, git, gold_blocks, gold_list, gold_namespaces, value_ranges
from ops.checks.lists import changed_paths, seed_files, sqlfluff, tool
from ops.checks.published import _schema_problems as _schema_problems
from ops.checks.published import dbt_compile, published_contract, published_v2_seeds, semantic_models
from ops.checks.published import published_v2_problems as published_v2_problems
from ops.checks.sources import (
    optional_parents,
    register,
    scheduler_worker,
    source_declarations,
    sql_code_cases,
    waiting_tests_cases,
)
from ops.checks.texts import gold_shape, model_headers, module_docstrings
from ops.checks.texts import table_type as table_type

ROOT = Path(__file__).resolve().parent.parent

ROOT_ALLOWED = {
    ".assembly",  # settings of the assembly line, and scenario checks that wait for their issue
    ".claude",  # project agents only (agents/*.md); everything else there is git-ignored
    ".github",
    ".spec-engine",  # baseline specs (brownfield audit): docs and their inventory scripts, not product code
    "docs",
    "ingestion",
    "ops",
    "portal",
    "warehouse",
    "run.py",
    "requirements.in",
    "requirements.txt",
    "pyproject.toml",
    "README.md",
    "AGENTS.md",
    "CLAUDE.md",
    ".gitignore",
    ".gitleaks.toml",
    ".gitattributes",
    ".sqlfluffignore",
    ".python-version",
    ".node-version",
}

WORKFLOWS = [
    "batch-labels.yml",
    "branch-cleanup.yml",
    "build.yml",
    "deploy-portal.yml",
    "dev.yml",
    "import-backlog.yml",
    "line-stop.yml",
    "line.yml",
    "ops.yml",
    "picture.yml",
    "pipeline.yml",
]

FORBIDDEN_SUFFIXES = {
    ".parquet",
    ".ipynb",
    ".csv",
    ".tsv",
    ".db",
    ".duckdb",
    ".sqlite",
    ".xls",
    ".xlsx",
    ".zip",
    ".gz",
    ".bz2",
    ".xz",
    ".tar",
    ".7z",
    ".pem",
    ".key",
    ".p12",
}

# Where a data file is committed: code lists (seeds, rows per source, rules of the parts), and stored samples of proofs.
CODE_LISTS = (
    ".assembly/agreed/",
    ".assembly/proof/ops/access/",  # finished lists that wait for the issue they belong to
    ".assembly/proof/warehouse/",
    "ops/access/",
    "warehouse/clean_rules/",
    "warehouse/dimension_lists/",
    "warehouse/dimension_rules/",
    "warehouse/kpi_rules/",
    "warehouse/seed_rows/",
    "warehouse/seeds/",
)

SAMPLES = "ops/proof/samples/"

SAMPLE_SUFFIXES = {".csv", ".tsv", ".zip", ".gz", ".xls", ".xlsx"}

# The starter notebook of the research kit, stored without results, and its waiting copy.
NOTEBOOKS = ("docs/research-kit/start.ipynb", ".assembly/proof/docs/research-kit/start.ipynb")

MAX_BYTES = 1_000_000
MAX_BYTES_BACKLOG = 5_000_000  # one file holds every issue of the product, and each is as small as possible

USES_LINE = re.compile(r"^\s*-?\s*uses:")

PINNED_ACTION = re.compile(r"uses:\s*(\./\S+|[\w./-]+@[0-9a-f]{40}\s+#\s*v\S+)")

PYTHON_PATHS = ["ingestion", "ops", "warehouse", "run.py", "portal/publish_index.py", "portal/cloudflare_setup.py"]

# Long description lines are prose for the reader; they are not wrapped.
YAMLLINT = (
    "{extends: default, ignore: [portal/app/node_modules/], rules: {line-length: disable, "
    "indentation: {indent-sequences: whatever}, document-start: disable, truthy: {check-keys: false}, "
    "comments: {min-spaces-from-content: 1}}}"
)


def tracked() -> list[Path]:
    """Files tracked by git (what a merge would put on main)."""
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True)
    return [Path(line) for line in out.stdout.splitlines()]


TEXT_SUFFIXES = {".md", ".py", ".yml", ".yaml", ".sql", ".toml", ".json", ".js", ".ts", ".tsx", ".txt", ".in"}

CONFLICT_MARKER = re.compile(r"^(<{7} |>{7} |={7}$)", re.MULTILINE)


def repository(files: list[Path]) -> list[str]:
    """Root allowlist, no dev/, the workflows, file size, type, emptiness and merge-conflict markers."""
    problems = [f"root: {name} is not allowed" for name in sorted({f.parts[0] for f in files} - ROOT_ALLOWED)]
    if any(f.parts[0] == "dev" for f in files):
        problems.append("dev/ must be deleted before merge")
    for f in files:
        if f.parts[0] == ".claude" and not (len(f.parts) == 3 and f.parts[1] == "agents" and f.suffix == ".md"):
            problems.append(f"{f}: only project agents (agents/*.md) are committed under .claude/")
    workflows = sorted(f.name for f in files if f.parent == Path(".github/workflows"))
    if workflows != WORKFLOWS:
        problems.append(f"workflows must be exactly {WORKFLOWS}, found {workflows}")
    for f in files:
        if not (ROOT / f).exists():  # deleted locally, not yet committed
            continue
        size = (ROOT / f).stat().st_size
        limit = MAX_BYTES_BACKLOG if f.name == "03_BACKLOG.json" else MAX_BYTES
        if size > limit:
            problems.append(f"{f}: {size:,} bytes is above {limit // MAX_BYTES} MB")
        if size == 0 and f.name != "__init__.py":
            problems.append(f"{f}: empty file")
        suffix, path = f.suffix.lower(), f.as_posix()
        allowed = (
            path in NOTEBOOKS
            or (suffix == ".csv" and path.startswith(CODE_LISTS))
            or (suffix in SAMPLE_SUFFIXES and path.startswith(SAMPLES))
        )
        if suffix in FORBIDDEN_SUFFIXES and not allowed:
            problems.append(f"{f}: {f.suffix} files are not committed")
        if f.name.startswith(".env") and f.name != ".env.example":
            problems.append(f"{f}: environment files are not committed (only .env.example)")
        if f.suffix.lower() in TEXT_SUFFIXES:
            text = (ROOT / f).read_text(encoding="utf-8", errors="replace")
            if CONFLICT_MARKER.search(text):
                problems.append(f"{f}: merge-conflict markers")
    return problems


PIP_INSTALL = re.compile(r"pip3? install\s+(.*)")
PYTHON_MODULE = re.compile(r"python -m ([a-z_]+(?:\.[a-z_]+)+)")


def no_start(module: str) -> list[str]:
    """A program that a workflow starts with python -m has a start of its own; without one it ends green and does
    nothing."""
    path = ROOT / (module.replace(".", "/") + ".py")
    if not path.is_file() or 'if __name__ == "__main__":' in path.read_text(encoding="utf-8"):
        return []
    return [f'{module} has no start (if __name__ == "__main__"), so this line does nothing']


def workflows(files: list[Path]) -> list[str]:
    """Every action in workflows and local actions is pinned by a full commit SHA with a version comment;
    every program started with python -m has a start of its own; every pip install there uses --require-hashes or pins
    each package with ==; every workflow declares workflow-level permissions, and neither the workflow nor a job uses
    write-all or read-all."""
    problems = []
    for f in files:
        if f.parts[:2] != (".github", "workflows") and not (
            f.parts[:2] == (".github", "actions") and f.stem == "action"
        ):
            continue
        for number, line in enumerate((ROOT / f).read_text().splitlines(), 1):
            if USES_LINE.match(line) and not PINNED_ACTION.search(line):
                problems.append(f"{f}:{number}: action not pinned by SHA with a version comment")
            for module in PYTHON_MODULE.findall(line):
                problems += [f"{f}:{number}: {fault}" for fault in no_start(module)]
            pip = PIP_INSTALL.search(line)
            if pip and "--require-hashes" not in line:
                packages = [word for word in pip.group(1).split() if not word.startswith("-")]
                if not packages or any("==" not in word for word in packages):
                    problems.append(f"{f}:{number}: pip install without --require-hashes or == pins")
        if f.parts[:2] == (".github", "workflows"):
            workflow = yaml.safe_load((ROOT / f).read_text()) or {}
            if "permissions" not in workflow:
                problems.append(f"{f}: no workflow-level permissions")
            scopes = [("workflow", workflow.get("permissions"))]
            scopes += [(job, (spec or {}).get("permissions")) for job, spec in (workflow.get("jobs") or {}).items()]
            for scope, value in scopes:
                if value in ("write-all", "read-all"):
                    problems.append(f"{f}: {scope} permissions {value}")
    return problems + alert_job()


def alert_job() -> list[str]:
    """pipeline.yml's notify job waits for every other job and sees none of the workflow-level secrets."""
    workflow = yaml.safe_load((ROOT / ".github/workflows/pipeline.yml").read_text())
    jobs = workflow["jobs"]
    notify = jobs.get("notify") or {}
    problems = [
        f"pipeline.yml: notify.needs misses {job}"
        for job in sorted(set(jobs) - {"notify"} - set(notify.get("needs") or []))
    ]
    secrets = sorted(k for k, v in (workflow.get("env") or {}).items() if "secrets." in str(v))
    exposed = [k for k in secrets if (notify.get("env") or {}).get(k, None) != ""]
    if exposed:
        problems.append(f"pipeline.yml: notify job must blank the workflow-level secrets {exposed}")
    return problems


def configuration(files: list[Path]) -> list[str]:
    """Every YAML parses; sources, runs and schedules are consistent (run.py)."""
    sys.path.insert(0, str(ROOT))
    from ingestion.common import scheduler
    import run

    problems = []
    for f in files:
        if f.suffix in (".yml", ".yaml") and (ROOT / f).exists():
            try:
                yaml.safe_load((ROOT / f).read_text())
            except yaml.YAMLError as exc:
                problems.append(f"{f}: {exc}")
    if problems:
        return problems
    problems += register(files)
    config = run.load_config()
    problems += run.config_problems(config)
    for source in [*config["sources"], "platform"]:
        missing = set(run.authorized(config, source)) - set(run.implemented(source))
        if missing:
            problems.append(f"{source}: authorized but not implemented: {sorted(missing)}")
    for name, activities in run.RUNS.items():
        unknown = set(activities) - set(run.ORDER)
        if unknown:
            problems.append(f"run {name!r}: unknown activities {sorted(unknown)}")
    problems += scheduler.validate(config, run.plan)
    problems += scheduler_worker(scheduler.DISPATCH_RUN)
    problems += full_rebuild(files)
    problems += gold_list(files)
    problems += gold_blocks(files)
    problems += value_ranges(files)
    problems += source_declarations(files)
    problems += optional_parents(files)
    problems += sql_code_cases()
    problems += waiting_tests_cases()
    problems += catalog_budget_cases()
    return problems


def request_log_outside_digest() -> list[str]:
    """DuckDB's request log (#3695) stays out of the shared build digest (warehouse/changed.py shared_digest): no
    dbt hook key in dbt_project.yml and no logging in the shared code, so the budget never changes every model's
    fingerprint (a full rebuild). Also prints the digest at the merge base and now: a difference means every model
    rebuilds after the merge, which a pull request must say (D52)."""
    import tempfile

    from warehouse import changed

    problems = []
    project = yaml.safe_load((ROOT / "warehouse" / "dbt_project.yml").read_text()) or {}
    hooks = sorted(k for k in project if k in ("on-run-start", "on-run-end"))
    if hooks:
        problems.append(f"warehouse/dbt_project.yml: {hooks} would put the catalog request log in every fingerprint")
    for name in changed.SHARED_CODE:
        root = (changed.PROJECT / name).resolve()
        for path in sorted(root.rglob("*.sql") if root.is_dir() else []):
            text = path.read_text(encoding="utf-8")
            if "enable_logging" in text or "duckdb_logs" in text:
                problems.append(f"{path.relative_to(ROOT)}: DuckDB's HTTP log belongs in warehouse/dbt_http_log.py")
    base = changed_paths()
    if base is None:
        print("     shared build digest: not compared (no merge base)")
        return problems
    with tempfile.TemporaryDirectory() as folder:
        shared = [f"warehouse/{name}" for name in changed.SHARED_CODE if not name.startswith("..")]
        archive = git("archive", "--format=tar", "-o", f"{folder}/base.tar", base[0], "--", "requirements.txt", *shared)
        if archive.returncode:
            print("     shared build digest: not compared (git archive of the merge base failed)")
            return problems
        subprocess.run(["tar", "-xf", f"{folder}/base.tar", "-C", folder], check=True)
        before = changed.shared_digest(Path(folder) / "warehouse")
    now = changed.shared_digest()
    state = "unchanged" if before == now else "CHANGED: every model's fingerprint changes (a full rebuild)"
    print(f"     shared build digest: merge base {before[:12]}, now {now[:12]}: {state}", flush=True)
    return problems


def catalog_budget_cases() -> list[str]:
    """The R2 Data Catalog budget (#3695) stays wired in: the budget logic against a fake store
    (catalog_budget.budget_cases), every catalog-heavy activity guarded and with a known ceiling, no source run that
    contains a shared model build, the `dbt retry` cap, DuckDB's HTTP log in dbt and the runners in the workflows."""
    from ingestion.common import catalog_budget
    import run
    from warehouse import build

    problems = catalog_budget.budget_cases()
    cfg = catalog_budget.config()
    heavy = {*run.PLATFORM_ACTIVITIES, "gold.observations", "dev"}
    problems += [f"catalog_budget.yaml: {a} is not guarded" for a in sorted(heavy - set(cfg["guarded"]))]
    known = {*run.ORDER, "dev", "default"}
    ops_scripts = {f"ops.{f.stem}" for f in (ROOT / "ops").glob("*.py") if not f.stem.startswith("_")}
    for name in sorted({*cfg["ceilings"], *cfg["guarded"]} - known - ops_scripts):
        problems.append(f"catalog_budget.yaml: {name} is not an activity, dev or an Ops script")
    bronze = {a for a in run.ORDER if a.startswith("bronze.")} | {"landing.archive", "archive.prune"}
    problems += [f"catalog_budget.yaml: {a} is not in loading" for a in sorted(bronze - set(cfg["loading"]))]
    if not 0 < int(cfg["refuse_at"]) < int(cfg["free_per_cycle"]):
        problems.append("catalog_budget.yaml: refuse_at must be below free_per_cycle")
    shared = set(run.RUNS[run.SOURCE_DATAFLOW]) & {*run.PLATFORM_ACTIVITIES, "gold.observations"}
    if shared:
        problems.append(f"run.py: a source's full dataflow must not contain platform activities: {sorted(shared)}")
    skipped = [{"unique_id": f"model.zohelo.m{i}", "status": "skipped"} for i in range(build.RETRY_MAX_NODES)]
    failing = [{"unique_id": "test.zohelo.t", "status": "fail"}]
    if build._retry_stop(failing + skipped) is None or build._retry_stop(failing + skipped[:-1]) is not None:
        problems.append(f"warehouse/build.py: no dbt retry may re-run more than {build.RETRY_MAX_NODES} nodes")
    import contextlib
    import io

    ran = [{"unique_id": "model.zohelo.m", "status": "success"}]
    with contextlib.redirect_stdout(io.StringIO()):  # the warning annotation
        silent = build._zero_requests(["dbt", "build"], ran, {})
        counted = build._zero_requests(["dbt", "build"], ran, {"config": 1})
        idle = build._zero_requests(["dbt", "build"], [{"unique_id": "model.zohelo.m", "status": "skipped"}], {})
    if silent is None or counted is not None or idle is not None:
        problems.append("warehouse/build.py: a dbt command that ran a node with no DuckDB catalog request must warn")
    profiles = (ROOT / "warehouse" / "profiles.yml").read_text()
    if "module: warehouse.dbt_http_log" not in profiles:
        problems.append("warehouse: dbt must log DuckDB's HTTP requests (the dbt_http_log plugin in profiles.yml)")
    problems += request_log_outside_digest()
    runner = "python -m ingestion.common.catalog_budget run "
    for workflow in ("dev.yml", "ops.yml"):
        if runner not in (ROOT / ".github" / "workflows" / workflow).read_text():
            problems.append(f"{workflow}: scripts run through `{runner}<activity> <module>`")
    if catalog_budget.OVERRIDE_ENV not in (ROOT / ".github" / "workflows" / "pipeline.yml").read_text():
        problems.append(f"pipeline.yml: {catalog_budget.OVERRIDE_ENV} (the owner's override) is not set")
    return problems


SCHEDULER_PACKAGES = {"pyyaml", "requests"}  # direct requirements `run.py schedule` may import

IMPORT_NAMES = {"dbt-core": "dbt", "dbt-duckdb": "dbt"}

BLOCKER = """
import runpy, sys
class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in BLOCKED:
            raise ImportError("the scheduler job does not install " + name)
sys.meta_path.insert(0, Block())
sys.argv = ["run.py", "schedule", "--check"]
runpy.run_path("run.py", run_name="__main__")
"""


def scheduler_imports() -> list[str]:
    """`run.py schedule` works with only the packages the scheduler job installs (#788 broke it)."""
    names = [re.split(r"[=<>\[ ]", line.strip())[0] for line in (ROOT / "requirements.in").read_text().splitlines()]
    blocked = {IMPORT_NAMES.get(n, n) for n in names if n and not n.startswith("#") and n not in SCHEDULER_PACKAGES}
    result = subprocess.run(
        [sys.executable, "-c", f"BLOCKED = {sorted(blocked)!r}\n{BLOCKER}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env={"PATH": "", "PYTHONPATH": str(ROOT)},
    )
    if result.returncode == 0:
        return []
    return [f"run.py schedule --check fails without {sorted(blocked)}: {result.stderr.strip().splitlines()[-1:]}"]


def main(only: list[str]) -> int:
    """Every rule, or only those named: the assembly line asks the quick ones after each answer of the coder."""
    files = tracked()
    checks = {
        "repository": lambda: repository(files),
        "workflows": lambda: workflows(files),
        "compile": lambda: tool([sys.executable, "-m", "compileall", "-q", *PYTHON_PATHS]),
        "module docstrings": lambda: module_docstrings(files),
        "ruff check": lambda: tool(["ruff", "check", *PYTHON_PATHS]),
        "ruff format": lambda: tool(["ruff", "format", "--check", *PYTHON_PATHS]),
        "yamllint": lambda: tool(["yamllint", "-s", "-d", YAMLLINT, "ingestion", "warehouse", "portal", ".github"]),
        "sqlfluff": sqlfluff,
        "model headers": lambda: model_headers(files),
        "dbt compile": dbt_compile,
        "configuration": lambda: configuration(files),
        "scheduler imports": scheduler_imports,
        "published contract": published_contract,
        "seed files": lambda: seed_files(files),
        "published v2 seeds": published_v2_seeds,
        "semantic models": semantic_models,
        "gold shape": lambda: gold_shape(files),
        "gold namespaces": lambda: gold_namespaces(files),
    }
    if unknown := set(only) - set(checks):
        print(f"no such rule: {', '.join(sorted(unknown))}")
        return 1
    failed = 0
    for name, check in checks.items():
        if only and name not in only:
            continue
        problems = check()
        print(f"{'FAIL' if problems else 'ok  '} {name}", flush=True)
        for problem in problems:
            print("     " + problem.replace("\n", "\n     "), flush=True)
        failed += bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
