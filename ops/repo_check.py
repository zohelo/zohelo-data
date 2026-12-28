#!/usr/bin/env python3
"""Check a change against the [auto] rules of docs/quality.md (no credentials needed).

The `check` job runs this on every pull request; anyone can run it locally before
pushing. Each check prints its findings; the exit code is 1 when any check fails.
dbt parse and the secret scan run as their own steps of the job; the offline dbt compile
(ops/dbt_compile.py) runs here.
"""

from __future__ import annotations

import ast
import csv
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import re
import subprocess
import sys

import yaml

from ops.checks.gold import (
    GOLD_ALIAS,
    MACRO_NAME,
    full_rebuild,
    git,
    gold_blocks,
    gold_list,
    gold_namespaces,
    value_ranges,
)
from ops.checks.sources import (
    optional_parents,
    register,
    scheduler_worker,
    source_declarations,
    sql_code_cases,
    waiting_tests_cases,
)

ROOT = Path(__file__).resolve().parent.parent

ROOT_ALLOWED = {
    ".assembly",  # settings of the assembly line, and scenario checks that wait for their issue
    ".claude",  # project agents only (.claude/agents/*.md); everything else there is git-ignored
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
            problems.append(f"{f}: only project agents (.claude/agents/*.md) are committed under .claude/")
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


def workflows(files: list[Path]) -> list[str]:
    """Every action in workflows and local actions is pinned by a full commit SHA with a version comment;
    every pip install there uses --require-hashes or pins each package with ==; every workflow declares
    workflow-level permissions, and neither the workflow nor a job uses write-all or read-all."""
    problems = []
    for f in files:
        if f.parts[:2] != (".github", "workflows") and not (
            f.parts[:2] == (".github", "actions") and f.stem == "action"
        ):
            continue
        for number, line in enumerate((ROOT / f).read_text().splitlines(), 1):
            if USES_LINE.match(line) and not PINNED_ACTION.search(line):
                problems.append(f"{f}:{number}: action not pinned by SHA with a version comment")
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


SQLFLUFF = "sqlfluff==4.4.0"  # pinned here so the workflow does not change when the version does

# A change to any of these can change how every model lints, so it lints all of them.
SQLFLUFF_ALL = ("pyproject.toml", ".sqlfluff", ".sqlfluffignore")


def changed_paths() -> tuple[str, list[str]] | None:
    """The merge base with the pull request's base branch (GITHUB_BASE_REF in the check job, main locally) and the
    paths changed against it: committed, uncommitted and untracked. None when there is no base to compare with."""
    base = f"origin/{os.environ.get('GITHUB_BASE_REF') or 'main'}"
    merge_base = git("merge-base", base, "HEAD")
    if merge_base.returncode:
        return None
    diff = git("diff", "--name-only", "--no-renames", merge_base.stdout.strip())
    new = git("ls-files", "--others", "--exclude-standard")
    if diff.returncode or new.returncode:
        return None
    return merge_base.stdout.strip(), sorted(set(diff.stdout.splitlines()) | set(new.stdout.splitlines()))


def macro_users(changed_macros: list[str], merge_base: str) -> set[str]:
    """The models that call a macro of a changed macro file, directly or through other macros. A name defined in
    the file now or at the merge base (a removed or renamed macro) counts; a mention of the name is a call."""
    texts = {
        f.relative_to(ROOT).as_posix(): f.read_text(encoding="utf-8") for f in ROOT.glob("warehouse/macros/**/*.sql")
    }
    names = set()
    for path in changed_macros:
        before = git("show", f"{merge_base}:{path}")
        names |= set(MACRO_NAME.findall(texts.get(path, "") + (before.stdout if before.returncode == 0 else "")))
    while names:
        mention = re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, names))) + r")\b")
        more = {name for text in texts.values() if mention.search(text) for name in MACRO_NAME.findall(text)}
        if more <= names:
            break
        names |= more
    if not names:
        return set()
    return {
        f.relative_to(ROOT).as_posix()
        for f in ROOT.glob("warehouse/models/**/*.sql")
        if mention.search(f.read_text(encoding="utf-8"))
    }


def sqlfluff_targets(changed: tuple[str, list[str]] | None) -> list[str]:
    """What sqlfluff lints: the models a change adds or edits and the models that call a changed macro (macro_users);
    all of warehouse/models when the change touches the lint settings (SQLFLUFF_ALL) or the pinned version, or when
    there is no base to compare with. The other models passed the same check when they merged (the `check` job gates
    every merge), and the jinja templater compiles every macro again for each file, which made linting all ~540
    models take most of the check's former 10 minutes (Bug #3336)."""
    if changed is None or any(path.startswith(SQLFLUFF_ALL) for path in changed[1]):
        return ["warehouse/models"]
    merge_base, paths = changed
    if f'SQLFLUFF = "{SQLFLUFF}"' not in git("show", f"{merge_base}:ops/repo_check.py").stdout:
        return ["warehouse/models"]
    models = {p for p in paths if p.startswith("warehouse/models/") and p.endswith(".sql") and (ROOT / p).exists()}
    macros = [p for p in paths if p.startswith("warehouse/macros/") and p.endswith(".sql")]
    return sorted(models | macro_users(macros, merge_base))


def sqlfluff() -> list[str]:
    """dbt models pass sqlfluff (settings in pyproject.toml), with the pinned version: the models the change adds or
    edits (sqlfluff_targets)."""
    from importlib import metadata

    targets = sqlfluff_targets(changed_paths())
    scope = "every model" if targets == ["warehouse/models"] else f"{len(targets)} changed models"
    print(f"     sqlfluff lints {scope}", flush=True)
    if not targets:
        return []

    try:
        installed = metadata.version("sqlfluff")
    except metadata.PackageNotFoundError:
        installed = None
    if installed != SQLFLUFF.split("==")[1]:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-q", SQLFLUFF], capture_output=True, text=True
        )
        if result.returncode:
            return [f"could not install {SQLFLUFF}: {result.stderr.strip()[-500:]}"]
    return tool([sys.executable, "-m", "sqlfluff", "lint", *targets, "--processes", "2", "--disable-progress-bar"])


def tool(command: list[str]) -> list[str]:
    """Run a linter; its output is the finding."""
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.returncode == 0:
        return []
    return [(result.stdout + result.stderr).strip()[-6000:] or f"{command[0]} failed"]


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


PUBLISHED = ROOT / "warehouse" / "published"

# Fixture path pattern (relative to warehouse/published/fixtures) → schema name in warehouse/published/schemas.
PUBLISHED_SCHEMAS = {  # Path.match matches from the right: v2 entries first ("status.json" matches "v2/status.json")
    "v2/catalog.json": "v2/catalog",
    "v2/latest.json": "v2/latest",
    "v2/calendar.json": "v2/calendar",
    "v2/status.json": "v2/status",
    "v2/briefs.json": "v2/briefs",
    "v2/kpi/*/series.json": "v2/series",
    "catalog/catalog.json": "catalog",
    "manifest.json": "manifest",
    "status.json": "status",
    "kpi/*/latest.json": "kpi_latest",
    "feed/changes.json": "feed_changes",
    "geo/*.geojson": "geo",
    "v2/topics.json": "v2/topics",
}

JSON_TYPES = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
    "null": lambda v: v is None,
}


def dbt_compile() -> list[str]:
    """Every dbt model and data test compiles offline to one statement that DuckDB parses (ops/dbt_compile.py)."""
    result = subprocess.run(
        [sys.executable, "-m", "ops.dbt_compile"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
    )
    if result.returncode == 0:
        return []
    return result.stdout.strip().splitlines()[-40:] or [result.stderr.strip()[-1500:] or "ops.dbt_compile failed"]


def published_contract() -> list[str]:
    """Each JSON or GeoJSON fixture of the published layer (docs/published.md) has every required key of
    its schema, and every present property has the schema's JSON type (recursing into objects and array
    items); every feature of a GeoJSON fixture has the level named by the file. Every published KPI of the
    catalog fixture outside publish.SKIP has a kpi/<kpi_key>/latest.json fixture (D26)."""
    import json

    fixtures = PUBLISHED / "fixtures"
    problems = []
    for fixture in sorted([*fixtures.rglob("*.json"), *fixtures.rglob("*.geojson")]):
        rel = fixture.relative_to(fixtures)
        name = next((n for pattern, n in PUBLISHED_SCHEMAS.items() if rel.match(pattern)), None)
        if name is None:
            problems.append(f"{rel}: no schema in PUBLISHED_SCHEMAS")
            continue
        schema = json.loads((PUBLISHED / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))
        data = json.loads(fixture.read_text(encoding="utf-8"))
        problems += [f"{rel}: {p}" for p in _schema_problems(data, schema, "$")]
        if fixture.suffix == ".geojson":
            for i, feature in enumerate(data.get("features") or []):
                level = ((feature or {}).get("properties") or {}).get("level")
                if level != fixture.stem:
                    problems.append(f"{rel}: feature {i} level {level!r} is not {fixture.stem!r}")
    # D26: every published KPI outside publish.SKIP has a latest.json fixture. SKIP is read with ast
    # because warehouse.publish imports duckdb.
    # The program is being divided (PUBL-001 and on), so its parts are read as one.
    parts = [ROOT / "warehouse" / "publish.py", *sorted((ROOT / "warehouse" / "publish_parts").glob("*.py"))]
    tree = ast.Module([n for p in parts for n in ast.parse(p.read_text(encoding="utf-8")).body], [])
    skip = next(
        set(ast.literal_eval(node.value))
        for node in tree.body
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "SKIP" for t in node.targets)
    )
    problems += domain_columns_problems(tree)
    catalog = json.loads((fixtures / "catalog" / "catalog.json").read_text(encoding="utf-8"))
    for kpi in catalog.get("kpis") or []:
        key = kpi.get("kpi_key")
        if kpi.get("status") != "published":
            continue
        latest = fixtures / "kpi" / str(key) / "latest.json"
        if key in skip:
            if latest.exists():
                problems.append(f"kpi/{key}/latest.json: {key!r} is in publish.SKIP and must have no latest.json (D26)")
        elif not latest.exists():
            problems.append(f"kpi/{key}/latest.json: missing for published KPI {key!r} (D26)")
        elif (found := json.loads(latest.read_text(encoding="utf-8")).get("kpi_key")) != key:
            problems.append(f"kpi/{key}/latest.json: kpi_key {found!r} is not {key!r}")
    v2 = {
        f.relative_to(fixtures / "v2").as_posix(): json.loads(f.read_text(encoding="utf-8"))
        for f in sorted((fixtures / "v2").rglob("*.json"))
        if f.name != "topics.json"
    }
    problems += [f"v2: {p}" for p in published_v2_problems(v2)]
    return problems


DOMAIN_SEED = Path("warehouse/seeds/domain.csv")

# Columns of seeds/domain.csv that stay out of the published domain files (catalog.json `domains`,
# catalog/dim_domain.parquet): internal Gold columns (P4, #3665: the subject area of a group or subgroup).
DOMAIN_INTERNAL_COLUMNS = ("subject_area",)


def domain_columns_problems(publish_tree: ast.Module) -> list[str]:
    """The header of seeds/domain.csv is publish.DOMAIN_COLUMNS followed by DOMAIN_INTERNAL_COLUMNS, so a new column
    of the seed is classified as published (DOMAIN_COLUMNS) or internal before it lands (#3669 contract review, note
    2: otherwise the allowlist leaves it out of catalog.json and dim_domain silently). publish_tree: warehouse/
    publish.py parsed (it imports duckdb, so DOMAIN_COLUMNS is read with ast)."""
    published = next(
        (
            tuple(ast.literal_eval(node.value))
            for node in publish_tree.body
            if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "DOMAIN_COLUMNS" for t in node.targets)
        ),
        None,
    )
    if published is None:
        return ["warehouse/publish.py: no DOMAIN_COLUMNS (the published columns of seeds/domain.csv)"]
    header = tuple((ROOT / DOMAIN_SEED).read_text(encoding="utf-8").splitlines()[0].split(","))
    expected = published + DOMAIN_INTERNAL_COLUMNS
    if header != expected:
        return [
            f"{DOMAIN_SEED}: header {', '.join(header)} is not publish.DOMAIN_COLUMNS + DOMAIN_INTERNAL_COLUMNS of "
            f"ops/repo_check.py ({', '.join(expected)}); classify a new column as published or internal"
        ]
    return []


PERIOD_FORMATS = {"M": r"[0-9]{4}-(0[1-9]|1[0-2])", "Q": r"[0-9]{4}-Q[1-4]", "A": r"[0-9]{4}"}


def published_v2_problems(files: dict[str, dict]) -> list[str]:
    """Cross-file rules of published contract v2 (docs/published.md) over the files of 06_published/v2/ by path
    (catalog.json, latest.json, calendar.json, status.json, kpi/<kpi_key>/series.json): every catalog KPI has its
    series.json and the reverse; units, geographies, sources, dimensions and members used are declared in the
    catalog; periods are sorted, unique and of the KPI's frequency, with first_period/last_period at the ends; a
    series with its own frequency (another than the KPI's) follows periods_by_frequency of it, whose lists are
    sorted, unique, of their frequency and each used; one series per geography × source × members; every series has
    one value or null per period of its own and at least one value; flags only on its periods; latest.json has one
    value per KPI and geography, taken from the shown-frequency total series of its source (period and value), never
    from a series of another frequency; next_release is the KPI's first calendar.json date.
    gold.publish runs it before writing v2 (warehouse/publish_v2.py); the published contract check on the fixtures."""
    import json

    problems = []
    for name in ("catalog.json", "latest.json", "calendar.json", "status.json"):
        if name not in files:
            problems.append(f"{name}: missing")
    if "catalog.json" not in files:
        return problems
    catalog = files["catalog.json"]
    kpis = {k["kpi_key"]: k for k in catalog.get("kpis", [])}
    units = {u["unit_key"] for u in catalog.get("units", [])}
    geos = {g["key"] for g in catalog.get("geographies", [])}
    sources = {s["source_key"] for s in catalog.get("sources", [])}
    members = {d["dimension_key"]: {m["key"] for m in d.get("members", [])} for d in catalog.get("dimensions", [])}
    if len(kpis) != len(catalog.get("kpis", [])):
        problems.append("catalog.json: a kpi_key occurs twice")
    for dim, keys in members.items():
        if "_T" in keys:
            problems.append(f"catalog.json: dimension {dim} lists the total _T as a member")
    series = {name.split("/")[1]: doc for name, doc in files.items() if name.startswith("kpi/")}
    problems += [f"kpi/{k}/series.json: missing for catalog KPI {k}" for k in kpis if k not in series]
    problems += [f"kpi/{k}/series.json: {k} is not in catalog.json" for k in series if k not in kpis]
    for key, kpi in kpis.items():
        where = f"catalog.json {key}"
        if kpi["unit_key"] not in units:
            problems.append(f"{where}: unit {kpi['unit_key']} not in units")
        problems += [f"{where}: geography {g} not in geographies" for g in kpi["geographies"] if g not in geos]
        problems += [f"{where}: source {s} not in sources" for s in kpi["source_keys"] if s not in sources]
        problems += [f"{where}: dimension {d} not in dimensions" for d in kpi["dimension_keys"] if d not in members]
    for key, doc in series.items():
        kpi = kpis.get(key)
        where = f"kpi/{key}/series.json"
        if kpi is None:
            continue
        periods = doc["periods"]
        if doc["kpi_key"] != key:
            problems.append(f"{where}: kpi_key {doc['kpi_key']} is not {key}")
        if doc["frequency"] != kpi["frequency"]:
            problems.append(f"{where}: frequency {doc['frequency']} is not the catalog's {kpi['frequency']}")
        if periods != sorted(set(periods)):
            problems.append(f"{where}: periods are not sorted and unique")
        fmt = PERIOD_FORMATS.get(doc["frequency"], ".*")
        problems += [f"{where}: period {p} is not {doc['frequency']}" for p in periods if not re.fullmatch(fmt, p)]
        if periods and (periods[0], periods[-1]) != (kpi["first_period"], kpi["last_period"]):
            problems.append(f"{where}: periods {periods[0]}…{periods[-1]} differ from the catalog's range")
        others = doc.get("periods_by_frequency", {})
        for frequency, axis in others.items():
            at = f"{where} periods_by_frequency.{frequency}"
            if frequency == doc["frequency"] or frequency not in PERIOD_FORMATS:
                problems.append(f"{at}: not another frequency than {doc['frequency']} of M, Q, A")
                continue
            if not axis or axis != sorted(set(axis)):
                problems.append(f"{at}: periods are empty or not sorted and unique")
            fmt = PERIOD_FORMATS[frequency]
            problems += [f"{at}: period {p} is not {frequency}" for p in axis if not re.fullmatch(fmt, p)]
            if not any(s.get("frequency") == frequency for s in doc["series"]):
                problems.append(f"{at}: no series has frequency {frequency}")
        series_keys = set()
        for i, s in enumerate(doc["series"]):
            at = f"{where} series[{i}]"
            series_key = (s["geography"], s["source_key"], json.dumps(s["members"], sort_keys=True))
            if series_key in series_keys:
                problems.append(f"{at}: geography, source and members occur twice")
            series_keys.add(series_key)
            own: list[str] | None = periods
            if "frequency" in s:
                own = others.get(s["frequency"])
                if own is None:
                    problems.append(f"{at}: frequency {s['frequency']} has no periods_by_frequency")
            if own is not None and len(s["values"]) != len(own):
                problems.append(f"{at}: {len(s['values'])} values for {len(own)} periods")
            if all(v is None for v in s["values"]):
                problems.append(f"{at}: no value")
            if s["geography"] not in kpi["geographies"]:
                problems.append(f"{at}: geography {s['geography']} not in the KPI's geographies")
            if s["source_key"] not in kpi["source_keys"]:
                problems.append(f"{at}: source {s['source_key']} not in the KPI's source_keys")
            if s["unit_key"] not in units:
                problems.append(f"{at}: unit {s['unit_key']} not in units")
            for dim, member in s["members"].items():
                if dim not in kpi["dimension_keys"] or member not in members.get(dim, set()):
                    problems.append(f"{at}: member {dim}={member} not declared")
            if own is not None:
                problems += [f"{at}: flag on unknown period {p}" for p in s.get("flags", {}) if p not in own]
    seen = set()
    for v in files.get("latest.json", {}).get("values", []):
        where = f"latest.json {v['kpi_key']} {v['geography']}"
        if (v["kpi_key"], v["geography"]) in seen:
            problems.append(f"{where}: occurs twice")
        seen.add((v["kpi_key"], v["geography"]))
        if v["kpi_key"] not in kpis:
            problems.append(f"{where}: KPI not in catalog.json")
            continue
        if v["geography"] not in kpis[v["kpi_key"]]["geographies"]:
            problems.append(f"{where}: geography not in the KPI's geographies")
        if v["kpi_key"] in series:
            doc = series[v["kpi_key"]]
            if v["period"] not in doc["periods"]:
                problems.append(f"{where}: period {v['period']} not in series.json periods")
            else:
                at = doc["periods"].index(v["period"])
                shown = [
                    s
                    for s in doc["series"]
                    if (s["geography"], s["source_key"]) == (v["geography"], v["source_key"])
                    and not s["members"]
                    and "frequency" not in s
                ]
                if not shown or shown[0]["values"][at] != v["value"]:
                    problems.append(f"{where}: value is not the shown-frequency series of {v['source_key']}")
        if v["unit_key"] not in units:
            problems.append(f"{where}: unit {v['unit_key']} not in units")
    first: dict[str, str] = {}
    for r in sorted(files.get("calendar.json", {}).get("releases", []), key=lambda r: r["date"]):
        for k in r["kpi_keys"]:
            if k not in kpis:
                problems.append(f"calendar.json {r['date']}: KPI {k} not in catalog.json")
            first.setdefault(k, r["date"])
    for key, kpi in kpis.items():
        if kpi["next_release"] != first.get(key):
            problems.append(f"catalog.json {key}: next_release {kpi['next_release']} is not {first.get(key)}")
    if "briefs.json" in files:
        problems += briefs_problems(
            files["briefs.json"], kpis, series, files.get("latest.json", {}), files.get("calendar.json", {})
        )
    return problems


def period_ordinal(period: str) -> int:
    """A v2 period as a number that grows by one per period of its frequency ('2025' → 2025, '2025-Q3' → 8102,
    '2025-09' → 24308)."""
    year = int(period[:4])
    if len(period) == 4:
        return year
    if period[5] == "Q":
        return year * 4 + int(period[6]) - 1
    return year * 12 + int(period[5:7]) - 1


def brief_change(value: float, before: float | None, change_unit: str) -> float | None:
    """The change of a brief against an earlier value: the difference for `pp` and `diff`, the relative change in %
    for `%` (None when the earlier value is not above zero); rounded to 6 decimals; None without an earlier value."""
    if before is None:
        return None
    if change_unit in ("pp", "diff"):
        return round(value - before, 6)
    if before <= 0:
        return None
    return round((value - before) / before * 100, 6)


def brief_extreme(periods: list[str], values: list[float | None], at: int, min_periods: int) -> dict | None:
    """Whether values[at] is the highest or lowest for at least ``min_periods`` observed values back: walking back
    from ``at``, every observed value is below it (highest) or above it (lowest) until ``since_period``, the last
    period with a value as high (as low) or more; ``since_period`` is None when no earlier value reaches it (a record
    over the whole series). ``periods`` counts the observed values passed. None when neither holds."""
    value = values[at]
    earlier = [(periods[i], values[i]) for i in range(at - 1, -1, -1) if values[i] is not None]
    for kind, beaten in (("highest", lambda v: v < value), ("lowest", lambda v: v > value)):
        count = 0
        since = None
        for period, v in earlier:
            if not beaten(v):
                since = period
                break
            count += 1
        if count >= min_periods:
            return {"kind": kind, "since_period": since, "periods": count}
    return None


PP_UNITS = ("index_py_100", "index_pp_100")  # 100 + a rate in %: the difference is in percentage points

DIFF_UNITS = ("gini_0_100", "balance")  # points on a bounded scale or a balance: a relative change means nothing


def brief_change_unit(aggregation: str, unit_key: str, values: list[float | None]) -> str:
    """How a brief states a change (docs/published.md, briefs.json): `pp` (the difference, in percentage points)
    for KPIs with aggregation `rate`, units in % (`pct…`) and the indices against the previous year or period;
    `diff` (the difference, in the value's own unit) for the Gini scale, balances and every series with a negative
    value (signed sums such as current-account or FDI balances in mln EUR); `%` (the relative change) for the
    other levels (counts, money, index levels, ratios). ``values`` are the series' values."""
    if aggregation == "rate" or unit_key.startswith("pct") or unit_key in PP_UNITS:
        return "pp"
    if unit_key in DIFF_UNITS or any(v is not None and v < 0 for v in values):
        return "diff"
    return "%"


def _utc(stamp: str) -> datetime:
    return datetime.strptime(stamp[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)


def briefs_problems(
    briefs: dict, kpis: dict[str, dict], series: dict[str, dict], latest: dict, calendar: dict
) -> list[str]:
    """Cross-file rules of briefs.json: each brief is one latest.json value (same source, unit, period, value,
    previous and year-ago value, flags), of a geography the file allows, at most once per KPI and geography;
    year_ago_period and year_ago_value are both set or both null, the year-ago value is the series' value of that
    period; changes, the change unit and the extreme are what the numbers give (brief_change, brief_change_unit,
    brief_extreme on the series of series.json); detected_at is at most window_days before generated_at and has its
    entry in detections (also within the window, one per KPI, geography and period); `detected` release dates are
    the detection day; next_release is the KPI's first calendar.json date after released_at; newest first."""
    problems = []
    shown = {(v["kpi_key"], v["geography"]): v for v in latest.get("values", [])}
    allowed = set(briefs.get("geographies", []))
    generated = _utc(briefs["generated_at"])
    window = timedelta(days=briefs.get("window_days", 0))
    dates: dict[str, list[str]] = {}
    for r in calendar.get("releases", []):
        for k in r["kpi_keys"]:
            dates.setdefault(k, []).append(r["date"])
    detections = {}
    for d in briefs.get("detections", []):
        key = (d["kpi_key"], d["geography"], d["period"])
        if key in detections:
            problems.append(f"briefs.json detections {key}: occurs twice")
        detections[key] = d
        if not timedelta(0) <= generated - _utc(d["detected_at"]) <= window:
            problems.append(f"briefs.json detections {key}: detected_at {d['detected_at']} outside the window")
    seen = set()
    entries = briefs.get("briefs", [])
    order = [(b["detected_at"], b["released_at"]) for b in entries]
    if order != sorted(order, reverse=True):
        problems.append("briefs.json: briefs are not sorted newest first (detected_at, released_at)")
    for b in entries:
        where = f"briefs.json {b['kpi_key']} {b['geography']}"
        if (b["kpi_key"], b["geography"]) in seen:
            problems.append(f"{where}: occurs twice")
        seen.add((b["kpi_key"], b["geography"]))
        if b["geography"] not in allowed:
            problems.append(f"{where}: geography not in the file's geographies")
        if not timedelta(0) <= generated - _utc(b["detected_at"]) <= window:
            problems.append(f"{where}: detected_at {b['detected_at']} is not within window_days of generated_at")
        found = detections.get((b["kpi_key"], b["geography"], b["period"]))
        if found is None or found["detected_at"] != b["detected_at"]:
            problems.append(f"{where}: no detections entry with its period and detected_at")
        if b["released_at_source"] == "detected" and b["released_at"] != b["detected_at"][:10]:
            problems.append(f"{where}: released_at {b['released_at']} of source detected is not the detection day")
        later = sorted(d for d in dates.get(b["kpi_key"], []) if d > b["released_at"])
        if b["next_release"] != (later[0] if later else None):
            problems.append(
                f"{where}: next_release {b['next_release']} is not the first calendar date after released_at"
            )
        if b["next_release"] is not None and b["next_release"] <= b["released_at"]:
            problems.append(f"{where}: next_release {b['next_release']} is not after released_at {b['released_at']}")
        v = shown.get((b["kpi_key"], b["geography"]))
        kpi = kpis.get(b["kpi_key"])
        doc = series.get(b["kpi_key"])
        if v is None or kpi is None or doc is None:
            problems.append(f"{where}: no latest.json value, catalog KPI or series.json")
            continue
        for field in ("source_key", "unit_key", "period", "value", "previous_period", "previous_value"):
            if b[field] != v[field]:
                problems.append(f"{where}: {field} {b[field]!r} is not latest.json's {v[field]!r}")
        for field in ("year_ago_value", "flags"):
            if b[field] != v[field]:
                problems.append(f"{where}: {field} {b[field]!r} is not latest.json's {v[field]!r}")
        if (b["year_ago_period"] is None) != (b["year_ago_value"] is None):
            problems.append(f"{where}: year_ago_period and year_ago_value must both be set or both be null")
        if b["year_ago_period"] is not None and period_ordinal(b["period"]) - period_ordinal(b["year_ago_period"]) != {
            "M": 12,
            "Q": 4,
        }.get(kpi["frequency"]):
            problems.append(f"{where}: year_ago_period {b['year_ago_period']} is not a year before {b['period']}")
        candidates = [
            s
            for s in doc["series"]
            if s["geography"] == b["geography"]
            and s["source_key"] == b["source_key"]
            and not s["members"]
            and "frequency" not in s
        ]
        if len(candidates) != 1 or b["period"] not in doc["periods"]:
            problems.append(f"{where}: no single total series of {b['source_key']} with period {b['period']}")
            continue
        values = candidates[0]["values"]
        at = doc["periods"].index(b["period"])
        if values[at] != b["value"]:
            problems.append(f"{where}: value {b['value']} is not series.json's {values[at]}")
        if b["year_ago_period"] is not None:
            ago = doc["periods"].index(b["year_ago_period"]) if b["year_ago_period"] in doc["periods"] else None
            if ago is None or values[ago] != b["year_ago_value"]:
                problems.append(f"{where}: year_ago_value {b['year_ago_value']} is not series.json's value")
        unit = brief_change_unit(kpi["aggregation"], b["unit_key"], values)
        if b["change_unit"] != unit:
            problems.append(f"{where}: change_unit {b['change_unit']} is not {unit}")
        if b["change"] != brief_change(b["value"], b["previous_value"], unit):
            problems.append(f"{where}: change {b['change']} does not follow from the values")
        if b["year_ago_change"] != brief_change(b["value"], b["year_ago_value"], unit):
            problems.append(f"{where}: year_ago_change {b['year_ago_change']} does not follow from the values")
        expected = brief_extreme(doc["periods"], values, at, briefs.get("extreme_min_periods", 12))
        if b["extreme"] != expected:
            problems.append(f"{where}: extreme {b['extreme']} is not {expected}")
    return problems


# What identifies a row of a code list (warehouse/seeds/<name>.csv, or the files of warehouse/seed_rows/<name>/): the
# columns dbt's tests or the readers treat as its key. A list without an entry is checked for repeated rows only.
SEED_KEYS = {
    "age": ["age_key"],
    "dimension": ["dimension_key"],
    "domain": ["domain_key"],
    "frequency": ["frequency_key"],
    "geography_v2": ["geography_key"],
    "indicator_additivity": ["source_system", "measure_key_pattern"],
    "indicator_subject": ["source_system", "measure_key_pattern"],
    "kpi": ["kpi_key"],
    "kpi_measure": ["kpi_key", "source_system", "measure_key_pattern"],
    "kpi_v2_map": ["v2_key", "source_key"],
    "licence": ["licence_key"],
    "map_age": ["source_system", "source_dimension", "source_code"],
    "map_sex": ["source_system", "source_dimension", "source_code"],
    "measure_name": ["measure_key"],
    "news_outlet": ["outlet_key"],
    "sex": ["sex_key"],
    "source": ["source_key"],
    "subject_area": ["subject_area"],
    "topic": ["topic_key"],
    "unit": ["unit_key"],
    "unit_decimals": ["unit_key"],
    "unit_map": ["source_system", "unit_code", "measure_key_pattern"],
}

# Lists kept as rows per source (warehouse/seed_rows.py, D36) whose rows name their source: in <source_system>.csv
# this column holds the file's own name, so a row cannot be put into another source's file.
SEED_ROW_OWNER = {
    "source": "source_key",
    "kpi_measure": "source_system",
    "indicator_additivity": "source_system",
    "indicator_subject": "source_system",
    "kpi_v2_map": "source_key",
    "unit_map": "source_system",
    "map_age": "source_system",
    "map_sex": "source_system",
}

# Optional trailing columns of a list kept per source: a file may leave them out (its rows then have none), so a
# column added to the published contract does not fail the source pull requests opened before it. A file that has
# the column has it at the end of the header, as _shared.csv does.
SEED_ROWS_OPTIONAL = {
    "unit": ["symbol_en"],  # #2556: English symbol where `symbol` is a Polish word or abbreviation
}

# Rows of _shared.csv when each list was split: the file holds the rows from before the split and takes no new
# ones (two pull requests appending to it would conflict again). Lower a number when rows leave the file.
SEED_ROWS_SHARED = {
    "source": 50,
    "licence": 42,
    "kpi": 138,
    "kpi_measure": 265,
    "kpi_v2_map": 192,
    "unit": 67,
    "unit_map": 211,
    "unit_decimals": 67,
}


def seed_file_problems(name: str, text: str, where: str = "") -> list[str]:
    """What is wrong with one seed CSV as a file; pure. The seed CSVs merge with git's union driver
    (.gitattributes, docs/source-registration.md): a local merge keeps the lines both sides added and never reports
    a conflict, so two pull requests that edited the same row, added the same row or changed the header leave
    both versions in the file. Those leftovers are the findings: a line that does not end with a line break (the
    next appended row would join it), a row whose number of fields differs from the header's, a second header
    line, a repeated row, and a key (SEED_KEYS) on two rows."""
    where = where or f"seeds: {name}.csv"
    if not text.endswith("\n"):
        return [f"{where}: the last line has no line break"]
    rows = list(csv.reader(text.splitlines(keepends=True)))
    header, body = rows[0], rows[1:]
    problems = [
        f"{where} row {number}: {len(row)} fields, the header has {len(header)}"
        for number, row in enumerate(body, start=2)
        if len(row) != len(header)
    ]
    # A second header line: the same first column name (both sides of a merge may have changed the header).
    again = {number for number, row in enumerate(body, start=2) if row[:1] == header[:1]}
    problems += [f"{where} row {number}: a second header line" for number in sorted(again)]
    seen: dict[tuple[str, ...], int] = {}
    for number, row in enumerate(body, start=2):
        if number not in again and seen.setdefault(tuple(row), number) != number:
            problems.append(f"{where} row {number}: the same row as row {seen[tuple(row)]}")
    key = SEED_KEYS.get(name)
    if key and all(column in header for column in key):
        at = [header.index(column) for column in key]
        first: dict[tuple[str, ...], int] = {}
        for number, row in enumerate(body, start=2):
            if len(row) != len(header) or number in again:
                continue
            value = tuple(row[i] for i in at)
            if first.setdefault(value, number) != number and seen[tuple(row)] == number:
                problems.append(
                    f"{where} row {number}: key {', '.join(key)} = {', '.join(value)} is also on row {first[value]}"
                )
    elif key:
        problems.append(f"{where}: key column {[c for c in key if c not in header]} is not in the header")
    return problems


def seed_rows_problems(name: str, texts: dict[str, str], sources: set[str], model: tuple[str, str] | None) -> list[str]:
    """What is wrong with one code list kept as rows per source (warehouse/seed_rows/<name>/, D36); pure.
    ``texts``: file stem → content; ``sources``: the declared source_system ids; ``model``: (path, text) of the
    model that reads the folder, warehouse/models/gold/seed_rows/<name>.sql or, for a promotion map read into
    gold_stage (docs/model.md rule 5), warehouse/models/gold_stage/seed_rows/<name>.sql; None when there is none.

    Every file is a clean table (seed_file_problems) with the header of the others, because the model reads the
    columns by name; a key (SEED_KEYS) is on one row across the files; a file is ``_shared.csv`` or named after a
    declared source; ``_shared.csv`` has no more rows than at the split (SEED_ROWS_SHARED); in a source's file the
    owner column (SEED_ROW_OWNER) holds that source; and the model reads this folder and names it in its config
    meta, which is what puts the files into its build fingerprint (warehouse/changed.py)."""
    from warehouse import seed_rows

    folder = f"warehouse/seed_rows/{name}"
    problems = []
    if model is None:
        problems.append(f"{folder}: no model warehouse/models/gold[_stage]/seed_rows/{name}.sql reads it")
    else:
        where, text = model
        if f"/seed_rows/{name}/*.csv'" not in text:
            problems.append(f"{where}: does not read seed_rows/{name}/*.csv")
        if not re.search(rf"meta\s*=\s*\{{\s*'{seed_rows.META}'\s*:\s*'{name}'\s*\}}", text):
            problems.append(f"{where}: config needs meta={{'{seed_rows.META}': '{name}'}}")
    headers: dict[str, list[str]] = {}
    keys: dict[tuple[str, ...], str] = {}
    for stem, text in sorted(texts.items()):
        where = f"{folder}/{stem}.csv"
        found = seed_file_problems(name, text, where)
        problems += found
        if stem != seed_rows.SHARED and stem not in sources:
            problems.append(
                f"{where}: the file is named after the source that adds the rows "
                f"(ingestion/sources/<source_system>.yaml); {stem} is not one"
            )
        if found:
            continue
        table = list(csv.reader(text.splitlines(keepends=True)))
        headers[stem] = table[0]
        if stem == seed_rows.SHARED and len(table) - 1 > SEED_ROWS_SHARED.get(name, 0):
            problems.append(
                f"{where}: {len(table) - 1} rows, it had {SEED_ROWS_SHARED.get(name, 0)} at the split and takes "
                f"no new ones: move the new rows to {folder}/<source_system>.csv (same header)"
            )
        owner = SEED_ROW_OWNER.get(name)
        if owner in table[0] and stem != seed_rows.SHARED:
            at = table[0].index(owner)
            problems += [
                f"{where} row {number}: {owner} {row[at]} belongs in {folder}/{row[at]}.csv"
                for number, row in enumerate(table[1:], start=2)
                if row[at] != stem
            ]
        if all(column in table[0] for column in SEED_KEYS.get(name, [])):
            at_key = [table[0].index(column) for column in SEED_KEYS.get(name, [])] or range(len(table[0]))
            for row in table[1:]:
                value = tuple(row[i] for i in at_key)
                if keys.setdefault(value, stem) != stem:
                    problems.append(f"{where}: {', '.join(value)} is also in {folder}/{keys[value]}.csv")
        if name == "unit" and "symbol_en" in table[0]:
            at_symbol, at_en = table[0].index("symbol"), table[0].index("symbol_en")
            problems += [
                f"{where} row {number}: symbol {row[at_symbol]!r} is a Polish abbreviation; give symbol_en (#2556)"
                for number, row in enumerate(table[1:], start=2)
                if row[at_symbol].endswith(".") and not row[at_en]
            ]
    optional = SEED_ROWS_OPTIONAL.get(name, [])
    first = headers.get(seed_rows.SHARED) or next(iter(headers.values()), [])
    base = [column for column in first if column not in optional]
    problems += [
        f"{folder}/{stem}.csv: the header differs from the other files of the list ({','.join(first)}"
        + (f"; {', '.join(optional)} may be left out" if optional else "")
        + ")"
        for stem, header in headers.items()
        if header[: len(base)] != base or any(column not in optional for column in header[len(base) :])
    ]
    return problems


# The folders of the models that read a list kept as rows per source: gold for the code lists, gold_stage for the
# promotion maps map_<dim> (docs/model.md "Source-specific dimensions", rule 5).
SEED_ROW_READERS = (Path("warehouse/models/gold/seed_rows"), Path("warehouse/models/gold_stage/seed_rows"))


def seed_files(files: list[Path]) -> list[str]:
    """Every code list is a clean table: the dbt seeds (seed_file_problems) and the lists kept as rows per source
    (seed_rows_problems). A list is one or the other: a seed CSV put back next to its folder fails."""
    from warehouse import declared

    problems = []
    lists: dict[str, dict[str, str]] = {}
    models: dict[str, str] = {}
    for f in sorted(files):
        if not (ROOT / f).exists():
            continue
        if f.parent == Path("warehouse/seeds") and f.suffix == ".csv":
            with open(ROOT / f, newline="", encoding="utf-8") as handle:
                problems += seed_file_problems(f.stem, handle.read())
        elif f.parts[:2] == ("warehouse", "seed_rows") and len(f.parts) == 4 and f.suffix == ".csv":
            with open(ROOT / f, newline="", encoding="utf-8") as handle:
                lists.setdefault(f.parts[2], {})[f.stem] = handle.read()
        elif f.parts[:2] == ("warehouse", "seed_rows"):
            problems.append(f"{f}: only warehouse/seed_rows/<list>/<source_system>.csv belongs here")
        elif f.parent in SEED_ROW_READERS and f.suffix == ".sql":
            if f.stem in models:
                problems.append(f"{f}: {models[f.stem][0]} reads the same list")
            models[f.stem] = (f.as_posix(), (ROOT / f).read_text(encoding="utf-8"))
    sources = set(declared.sources())
    for name, texts in lists.items():
        problems += seed_rows_problems(name, texts, sources, models.get(name))
        if (ROOT / "warehouse" / "seeds" / f"{name}.csv").exists():
            problems.append(
                f"warehouse/seeds/{name}.csv: the list is kept in warehouse/seed_rows/{name}/ (D36, "
                f"docs/source-registration.md): move your rows to warehouse/seed_rows/{name}/<source_system>.csv "
                "(same header) and delete this file"
            )
    problems += [
        f"{models[name][0]}: no folder warehouse/seed_rows/{name}/" for name in sorted(set(models) - set(lists))
    ]
    seeds = {f.stem for f in files if f.parent == Path("warehouse/seeds") and f.suffix == ".csv"}
    owners = {
        name.removeprefix("gold."): source
        for source, config in declared.sources().items()
        for name in config.get("gold") or []
        if name.removeprefix("gold.") in seeds
    }
    texts = {
        f.name: (ROOT / f).read_text(encoding="utf-8")
        for f in files
        if f.parent == Path("warehouse/seeds") and f.suffix in (".yml", ".yaml") and (ROOT / f).exists()
    }
    problems += seed_properties_problems(texts, owners, sources)
    return problems


def seed_properties_problems(texts: dict[str, str], owners: dict[str, str], sources: set[str]) -> list[str]:
    """Where a dbt seed's properties are written (D34, docs/source-registration.md, "Seeds of one source"); pure.
    texts: file name in warehouse/seeds/ -> its text; owners: seed -> the source whose `gold:` lists it. A seed of
    one source is described in warehouse/seeds/_<source_system>.yml, a shared seed (warehouse.yaml `gold`) in
    _seeds.yml, so a new source appends to no shared file."""
    problems = []
    for file, text in sorted(texts.items()):
        where = f"warehouse/seeds/{file}"
        stem = file.rsplit(".", 1)[0]
        source = stem[1:] if stem.startswith("_") else None
        if stem != "_seeds" and source not in sources:
            problems.append(f"{where}: seed properties go in _seeds.yml (shared) or _<source_system>.yml")
            continue
        entries = (yaml.safe_load(text) or {}).get("seeds") or []
        for entry in entries:
            name = entry.get("name") if isinstance(entry, dict) else None
            owner = owners.get(name)
            if owner and stem == "_seeds":
                problems.append(
                    f"{where}: seed {name} is listed in `gold:` of ingestion/sources/{owner}.yaml; describe it "
                    f"in warehouse/seeds/_{owner}.yml"
                )
            elif owner and source != owner:
                problems.append(f"{where}: seed {name} belongs to {owner}; describe it in warehouse/seeds/_{owner}.yml")
            elif not owner and stem != "_seeds":
                problems.append(
                    f"{where}: seed {name} is not in `gold:` of ingestion/sources/{source}.yaml; a shared seed "
                    "is described in warehouse/seeds/_seeds.yml"
                )
    return problems


def published_v2_seeds() -> list[str]:
    """Seeds of published contract v2: frequency (M, Q or A), aggregation and polarity are one value per v2 key of
    kpi_v2_map.csv; a concept with a ready kpi_v2_map row (in v2 whatever its status, O37) has definition_en and
    definition_pl in kpi.csv; every unit of
    unit.csv has decimals in unit_decimals.csv; kpi_member.csv names v2 keys of the map."""
    from warehouse.seed_rows import rows

    problems = []
    v2map = rows("kpi_v2_map")
    for field in ("frequency", "aggregation", "polarity"):
        values: dict[str, set[str]] = {}
        for r in v2map:
            values.setdefault(r["v2_key"], set()).add(r[field])
        problems += [f"kpi_v2_map.csv {k}: several {field} values {sorted(v)}" for k, v in values.items() if len(v) > 1]
    problems += [
        f"kpi_v2_map.csv {r['v2_key']}: frequency {r['frequency']} is not M, Q or A"
        for r in v2map
        if r["frequency"] not in PERIOD_FORMATS
    ]
    ready = {r["concept_key"] for r in v2map if r["concept_key"] and r["status"] == "ready"}
    for kpi in rows("kpi"):  # O37: a concept with a ready map row reaches v2 whatever its status
        if kpi["kpi_key"] in ready:
            for field in ("definition_en", "definition_pl"):
                if not kpi[field]:
                    problems.append(f"kpi.csv {kpi['kpi_key']}: v2 concept (ready map row) without {field}")
    decimals = {r["unit_key"] for r in rows("unit_decimals")}
    problems += [
        f"unit_decimals.csv: no decimals for unit {u['unit_key']}"
        for u in rows("unit")
        if u["unit_key"] not in decimals
    ]
    keys = {r["v2_key"] for r in v2map}
    problems += [
        f"kpi_member.csv: {r['v2_key']} is not a v2 key of kpi_v2_map.csv"
        for r in rows("kpi_member")
        if r["v2_key"] not in keys
    ]
    return problems


def _schema_problems(value: object, schema: dict, where: str) -> list[str]:
    types = schema.get("type")
    types = [types] if isinstance(types, str) else types or []
    if types and not any(JSON_TYPES[t](value) for t in types):
        return [f"{where}: expected {'|'.join(types)}, got {type(value).__name__}"]
    problems = []
    if "enum" in schema and value not in schema["enum"]:
        problems.append(f"{where}: {value!r} is not one of {schema['enum']}")
    pattern = schema.get("pattern")
    if isinstance(value, str) and pattern and re.search(pattern, value) is None:
        problems.append(f"{where}: {value!r} does not match {pattern}")
    if isinstance(value, dict):
        problems += [f"{where}: missing required key {k!r}" for k in schema.get("required", []) if k not in value]
        for key, sub in schema.get("properties", {}).items():
            if key in value:
                problems += _schema_problems(value[key], sub, f"{where}.{key}")
    if isinstance(value, list) and len(value) < schema.get("minItems", 0):
        problems.append(f"{where}: {len(value)} items, fewer than {schema['minItems']}")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            problems += _schema_problems(item, schema["items"], f"{where}[{i}]")
    return problems


def semantic_models() -> list[str]:
    """No semantic model reads a metrics table (gold.metrics_<kpi>, poc_metrics_*): the tables were deleted in P1 of
    the Gold redesign (#3609, D51) and KPIs are metrics on the facts (O55); then the KPI metric rules (kpi_metrics).
    The semantic models are those of semantic_models/*.yml (gold.yml: the subject facts, generated; dimensions.yml)."""
    semantic: dict[str, list] = {"semantic_models": []}
    for path in sorted((ROOT / "warehouse" / "semantic_models").glob("*.yml")):
        spec = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        semantic["semantic_models"] += spec.get("semantic_models") or []
    problems = [
        f"semantic models: {entry.get('name')} reads a metrics table ({entry.get('model')}); KPIs are metrics on "
        "the facts under semantic_models/kpi/ (O55, D51)"
        for entry in semantic.get("semantic_models") or []
        if METRICS_TABLE.search(str(entry.get("model", "")))
    ]
    return problems + kpi_metrics(semantic)


METRICS_TABLE = re.compile(r"\bref\(\s*['\"](?:poc_)?metrics_\w+['\"]\s*\)|\bgold\.metrics_\w+")

KPI_FACT_ENTITIES = {"series", "measure", "geography"}


def kpi_metrics(semantic: dict) -> list[str]:
    """Gold redesign P1 (#3609): the KPI metric files under warehouse/semantic_models/kpi/ are exactly what
    `python -m warehouse.semantic` generates and every published KPI has one. The semantic models they read keep
    what their filters and #2509 need: each fact model the entities series, measure, geography and the dimensions
    source_system, geography_key; measure the dimensions unit and kpi_keys; geography the dimension
    geography_level; series the dimension is_total."""
    from warehouse import seed_rows
    from warehouse import semantic as kpi_semantic

    problems = [f"semantic models: {p}" for p in kpi_semantic.problems()]
    models = {m.get("name"): m for m in semantic.get("semantic_models") or []}

    def names(model: dict, kind: str) -> set[str]:
        return {item.get("name") for item in model.get(kind) or []}

    for name in [n for n in models if str(n).startswith("fact_")]:
        for missing in sorted(KPI_FACT_ENTITIES - names(models[name], "entities")):
            problems.append(f"semantic models: {name} has no entity {missing}")
        for missing in sorted({"source_system", "geography_key"} - names(models[name], "dimensions")):
            problems.append(f"semantic models: {name} has no dimension {missing}")
    for name, wanted in (
        ("measure", {"unit", "kpi_keys"}),
        ("geography", {"geography_level"}),
        ("series", {"is_total"}),
    ):
        for missing in sorted(wanted - names(models.get(name) or {}, "dimensions")):
            problems.append(f"semantic models: {name} has no dimension {missing}")
    defined = kpi_semantic.defined()
    for row in seed_rows.rows("kpi"):
        if row["status"] == "published" and row["kpi_key"] not in defined:
            problems.append(f"semantic models: published KPI {row['kpi_key']} has no semantic_models/kpi file")
    return problems


GOLD_SHAPE = Path("ops/gold_shape.yaml")

GOLD_MODELS = Path("warehouse/models/gold")  # models/gold only: the staging of models/gold_stage is no shape target

FREQUENCY_FACT = re.compile(
    r"^(poc_)?fact_(annual|yearly|semiannual|halfyearly|quarterly|monthly|weekly|daily|hourly)(_|$)"
)

NOT_ENTITY = re.compile(
    r"^(poc_|dim_|fact_|bridge_|map_|geo_)|_breakdown(_slot|_member|_bridge)?$"
)  # P3 source dims (D50)

NOT_ENTITY_FOLDERS = {"seed_rows", "topics"}

# P3 (#3649): Gold holds no breakdown JSON; a combination dimension (`breakdown_sk`) replaces it. The build stages of
# models/gold_stage keep it as the input of poc_series_key() and are not checked.
BREAKDOWN_JSON = ("breakdown_json", "breakdown_label_json")

BREAKDOWN_JSON_ALIAS = re.compile(r"\bas\s+[\"`]?(breakdown_json|breakdown_label_json)\b", re.IGNORECASE)

BREAKDOWN_JSON_TOKEN = re.compile(r"\bbreakdown(_label)?_json\b", re.IGNORECASE)

SQL_COMMENT = re.compile(r"--[^\n]*|/\*.*?\*/|\{#.*?#\}", re.DOTALL)

ENTITY_SQL = Path("warehouse/entity")

# P4 (#3665): a Gold fact model is a subject fact named from seeds/subject_area.csv (ops/gold_shape.yaml).
SUBJECT_AREAS = Path("warehouse/seeds/subject_area.csv")

FACT_MODEL = re.compile(r"^(poc_)?fact_")

# D55 (#3674): the approved splits of a subject area into several facts, and why a subject area may split.
FACT_PARTS = Path("warehouse/seeds/fact_part.csv")

FACT_PART_REASONS = ("grain", "fact_type", "size", "licence")

FACT_TYPES = ("periodic_snapshot", "transaction", "accumulating_snapshot", "factless")


def breakdown_json_alias(path: Path) -> bool:
    """The SQL (comments removed) names a column breakdown_json or breakdown_label_json with `as`, anywhere in it
    (also in a CTE: stricter than the final select list, and needs no parser for the Jinja)."""
    if not (ROOT / path).exists():
        return False
    return bool(BREAKDOWN_JSON_ALIAS.search(SQL_COMMENT.sub(" ", (ROOT / path).read_text(encoding="utf-8"))))


def breakdown_json_reader(path: Path) -> bool:
    """The SQL (comments removed) names breakdown_json or breakdown_label_json anywhere: as an output column, a
    pass-through (`select s.breakdown_json`) or an input it reads. A models/gold model may not touch the JSON at all."""
    if not (ROOT / path).exists():
        return False
    return bool(BREAKDOWN_JSON_TOKEN.search(SQL_COMMENT.sub(" ", (ROOT / path).read_text(encoding="utf-8"))))


def breakdown_json_tables() -> set[str]:
    """`observations.<table>` for every per-block table (warehouse/observations.py TABLES, D35) with a breakdown JSON
    column: declared in its `columns`, or produced by its entity SQL warehouse/entity/<model>.sql."""
    try:
        from warehouse import observations
    except ValueError:  # a bad `gold_observations:` declaration; reported by the check `configuration`
        return set()
    return {
        f"observations.{table}"
        for table, spec in observations.TABLES.items()
        if any(name in BREAKDOWN_JSON for name, _ in spec["columns"])
        or breakdown_json_alias(ENTITY_SQL / f"{spec['model']}.sql")
    }


def fact_name(
    table: str, subjects: dict[str, dict[str, str]], parts: dict[str, dict[str, dict[str, str]]], words: list[str]
) -> tuple[str, str, str] | None:
    """(subject, part, frequency word) of a fact table name fact_<subject>[_<part>][_<frequency>] (D55, #3674), or
    None; pure. subject is a row of seeds/subject_area.csv, part ("" for none) a row of seeds/fact_part.csv for that
    subject, frequency ("" for none) one of ``words``; a statistical subject needs its frequency."""
    rest = table.removeprefix("poc_").removeprefix("fact_")
    for subject in sorted(subjects, key=len, reverse=True):
        if rest != subject and not rest.startswith(subject + "_"):
            continue
        tail = rest[len(subject) + 1 :]
        word = next((w for w in words if tail == w or tail.endswith("_" + w)), "")
        part = tail[: len(tail) - len(word)].removesuffix("_") if word else tail
        if part and part not in parts.get(subject, {}):
            continue
        if not word and subjects[subject]["kind"] == "statistical":
            continue
        return subject, part, word
    return None


def subject_fact_problem(
    table: str,
    meta: dict,
    columns: set[str],
    subjects: dict[str, dict[str, str]],
    frequencies: dict[str, str],
    parts: dict[str, dict[str, dict[str, str]]] | None = None,
) -> str | None:
    """Why a Gold fact model (table: its name without poc_, or its alias) is not a subject fact of the target model
    (P4, #3665; parts D55, #3674), or None; pure. The name is fact_<subject_area>[_<part>]_<frequency> (fact_name)
    with subject_area a row of seeds/subject_area.csv, part a row of seeds/fact_part.csv for it and frequency a word
    of ops/gold_shape.yaml `subject_fact_frequencies` (an event or snapshot subject may leave the frequency out); its
    properties declare meta table_type fact, grain (a non-empty list of column names, each a column of its
    properties file when that lists columns) and fact_type, the subject's (a part split for its fact type, reason
    fact_type, declares another one)."""
    parts = parts or {}
    words = sorted(frequencies.values(), key=len, reverse=True)
    named = fact_name(table, subjects, parts, words)
    if not named:
        rest = table.removeprefix("poc_").removeprefix("fact_")
        return (
            f"fact_{rest} is not fact_<subject_area>[_<part>]_<frequency> (subject areas of {SUBJECT_AREAS}, parts of "
            f"{FACT_PARTS}, frequencies {', '.join(frequencies.values())} of {GOLD_SHAPE} subject_fact_frequencies)"
        )
    subject, part, _ = named
    if meta.get("table_type") != "fact":
        return f"meta table_type {meta.get('table_type')!r} is not 'fact' in its properties file"
    grain = meta.get("grain")
    if not isinstance(grain, list) or not grain or not all(isinstance(c, str) and c for c in grain):
        return "no meta grain (a non-empty list of the columns of one row) in its properties file"
    missing = sorted(set(grain) - columns) if columns else []
    if missing:
        return f"meta grain names {missing}, not columns of its properties file"
    expected = subjects[subject]["fact_type"]
    if part and parts[subject][part]["reason"] == "fact_type":
        if meta.get("fact_type") not in FACT_TYPES or meta.get("fact_type") == expected:
            return (
                f"meta fact_type {meta.get('fact_type')!r}: part {part} is split for its fact type ({FACT_PARTS}), "
                f"so it is one of {', '.join(FACT_TYPES)} other than the subject's {expected!r}"
            )
    elif meta.get("fact_type") != expected:
        return f"meta fact_type {meta.get('fact_type')!r} is not {expected!r} ({SUBJECT_AREAS})"
    return None


def read_csv(path: Path) -> list[dict[str, str]]:
    """The rows of a CSV file of the repository; none when it does not exist."""
    if not (ROOT / path).exists():
        return []
    with open(ROOT / path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def fact_part_problems(subjects: dict[str, dict[str, str]], words: list[str]) -> list[str]:
    """seeds/fact_part.csv (D55, #3674): each row names a subject area of seeds/subject_area.csv, a part that is a
    lower snake-case noun (no frequency word, so a name splits one way), a reason of FACT_PART_REASONS, its grain and
    when it was decided; (subject_area, part) is unique."""
    problems, seen = [], set()
    for number, row in enumerate(read_csv(FACT_PARTS), 2):
        subject, part = row.get("subject_area") or "", row.get("part") or ""
        where = f"{FACT_PARTS}:{number}"
        if subject not in subjects:
            problems.append(f"{where}: subject_area {subject!r} is not a row of {SUBJECT_AREAS}")
        if not re.fullmatch(r"[a-z][a-z0-9]*(_[a-z0-9]+)*", part) or any(
            part == w or part.endswith("_" + w) for w in words
        ):
            problems.append(f"{where}: part {part!r} is not a lower snake-case noun without a frequency word")
        if row.get("reason") not in FACT_PART_REASONS:
            problems.append(f"{where}: reason {row.get('reason')!r} is not one of {', '.join(FACT_PART_REASONS)}")
        if not (row.get("grain") or "").strip() or not (row.get("decided") or "").strip():
            problems.append(f"{where}: grain and decided are required")
        if (subject, part) in seen:
            problems.append(f"{where}: {subject} {part} is listed twice")
        seen.add((subject, part))
    return problems


BRIDGE = re.compile(r"bridge_[a-z0-9]+(_[a-z0-9]+)+")


def table_type(table: str, conformed: set[str], sources: set[str]) -> str | None:
    """The D55 table type a Gold table name has (#3674, docs/model.md "Gold structure and naming"), or None; pure.
    A fact_* name is a fact here; whether it is a valid subject fact is the rule subject_facts."""
    if table.startswith("fact_"):
        return "fact"
    if table.startswith("dim_"):
        name = table.removeprefix("dim_")
        if name in conformed:
            return "conformed_dimension"
        if any(name.startswith(source + "_") and len(name) > len(source) + 1 for source in sources):
            return "source_dimension"
        return None
    return "bridge" if BRIDGE.fullmatch(table) else None


def per_block_names(family: set[str], subjects: dict[str, dict[str, str]], frequencies: dict[str, str]) -> set[str]:
    """`observations.<table>` for every table the per-block writer (warehouse/observations.py, D35) writes that is not
    of the fixed family (ops/gold_shape.yaml per_block_tables and transitional_per_block_tables, written as
    gold.<source>_<table>) and every subject fact it can write that is not fact_<statistical subject>_<frequency>."""
    try:
        from warehouse import observations
    except ValueError:  # a bad `gold_observations:` declaration; reported by the check `configuration`
        return set()
    words = sorted(frequencies.values(), key=len, reverse=True)
    bad = {f"observations.{table}" for table in observations.TABLES if table not in family}
    for fact in observations.fact_names():
        named = fact_name(fact, subjects, {}, words)
        if not named or subjects[named[0]]["kind"] != "statistical" or not named[2]:
            bad.add(f"observations.{fact}")
    return bad


def gold_shape_violations(
    files: list[Path],
    identifiers: list[str],
    frequencies: dict[str, str] | None = None,
    details: dict[str, str] | None = None,
    spec: dict | None = None,
) -> dict[str, set[str]]:
    """Gold models against the target model of #3604 (docs/model.md "Target model") and the table types of D55
    (#3674, "Gold structure and naming"), by rule. ``details`` (when given) receives, per name, why it breaks its
    rule; ``spec`` is ops/gold_shape.yaml (the D55 lists)."""
    spec = spec or {}
    frequencies = frequencies or {}
    models = {f.stem: f for f in files if f.suffix in (".sql", ".py") and f.parent.is_relative_to(GOLD_MODELS)}
    sources = {f.stem for f in files if f.parent == Path("ingestion/sources") and f.suffix == ".yaml"}
    columns: dict[str, set[str]] = {}
    metas: dict[str, dict] = {}
    yaml_aliases: dict[str, str] = {}  # an alias set under `config:` in the properties file
    for f in files:
        if f.suffix == ".yml" and f.parent.is_relative_to(GOLD_MODELS) and (ROOT / f).exists():
            for model in (yaml.safe_load((ROOT / f).read_text(encoding="utf-8")) or {}).get("models") or []:
                columns.setdefault(model["name"], set()).update(c["name"] for c in model.get("columns") or [])
                meta = {**(model.get("meta") or {}), **((model.get("config") or {}).get("meta") or {})}
                metas.setdefault(model["name"], {}).update(meta)
                if (model.get("config") or {}).get("alias"):
                    yaml_aliases[model["name"]] = str(model["config"]["alias"])
    subjects = {row["subject_area"]: row for row in read_csv(SUBJECT_AREAS)}
    parts: dict[str, dict[str, dict[str, str]]] = {}
    for row in read_csv(FACT_PARTS):
        parts.setdefault(row.get("subject_area") or "", {})[row.get("part") or ""] = row
    conformed = set(spec.get("conformed_dimensions") or [])
    # models of 10 Dec with a name of no type: one that gets its name by an alias need not declare its type as well
    renamed = set((spec.get("grandfathered") or {}).get("untyped") or [])
    family = set(spec.get("per_block_tables") or []) | set(spec.get("transitional_per_block_tables") or [])
    official = re.compile("|".join(f"(?:{pattern})" for pattern in identifiers) or r"(?!)")
    found: dict[str, set[str]] = {
        "metrics_models": set(),
        "frequency_facts": set(),
        "per_source_copies": set(),
        "entity_tables_without_identifier": set(),
        "breakdown_json_columns": breakdown_json_tables(),
        "subject_facts": set(),
        "untyped": per_block_names(family, subjects, frequencies),
        "table_type": set(),
        "gold_lists": set(),
        # dbt seeds build into gold too: a code list is no fact, dimension or bridge, so a new one is a decision
        "seeds": {f.stem for f in files if f.parent.is_relative_to(Path("warehouse/seeds")) and f.suffix == ".csv"},
    }
    details = details if details is not None else {}
    tables: dict[str, str] = {}  # table name -> model
    for name, f in models.items():
        if set(BREAKDOWN_JSON) & columns.get(name, set()) or breakdown_json_reader(f):
            found["breakdown_json_columns"].add(name)
        found_alias = GOLD_ALIAS.search((ROOT / f).read_text(encoding="utf-8")) if (ROOT / f).exists() else None
        alias = (found_alias.group(1) if found_alias else None) or yaml_aliases.get(name)  # config() wins, as in dbt
        tables[alias or name] = name
        if name.startswith("poc_metrics_"):
            found["metrics_models"].add(name)
        if FREQUENCY_FACT.match(name) or (alias and FREQUENCY_FACT.match(alias)):
            found["frequency_facts"].add(name)
        elif FACT_MODEL.match(name) or (alias and FACT_MODEL.match(alias)):
            table = alias if alias and FACT_MODEL.match(alias) else name
            meta, cols = metas.get(name, {}), columns.get(name, set())
            why = subject_fact_problem(table, meta, cols, subjects, frequencies, parts)
            if why:
                found["subject_facts"].add(name)
                details[name] = why
        if not name.startswith(("poc_build_", "poc_metrics_")):
            for source in sources:
                stem = name.removesuffix(f"_{source}")
                if stem != name and any(f"{stem}_{other}" in models for other in sources - {source}):
                    found["per_source_copies"].add(name)
        kind, said = table_type(alias or name, conformed, sources), metas.get(name, {}).get("table_type")
        if kind is None and said == "report":  # counts about the tables, beside the four types (DIM-008)
            continue
        entity = not NOT_ENTITY.search(name) and not NOT_ENTITY_FOLDERS & set(f.parts)
        if entity and not any(official.fullmatch(column) for column in columns.get(name, ())):
            found["entity_tables_without_identifier"].add(name)
        # D55: the table (alias, else file name) is of one type, and the file name drops the retired prefix poc_
        if kind is None or name.startswith("poc_"):
            found["untyped"].add(name)
        elif kind != "fact" and said != kind and (said is not None or name not in renamed):  # facts: subject_facts
            found["table_type"].add(name)
            details[name] = f"declare meta table_type {kind!r}, not {said!r}"
    # D55: a source's `gold:` list names gold.* tables of a type, its own per-block family or a models/gold model
    # (whose name the rules above check)
    from warehouse import declared

    words = sorted(frequencies.values(), key=len, reverse=True)
    written = set(declared.gold())  # a name that no program writes any more has no effect (OPER-032)
    for source, config in sorted(declared.sources().items()):
        for entry in config.get("gold") or []:
            table = str(entry).removeprefix("gold.")
            if (
                str(entry) not in written
                or table == str(entry)
                or table in tables
                or table in {f"{source}_{t}" for t in family}
            ):
                continue
            kind = table_type(table, conformed, sources)
            if kind == "fact" and not fact_name(table, subjects, parts, words):
                kind = None
            if kind is None:
                found["gold_lists"].add(table)
                details.setdefault(table, f"in `gold:` of ingestion/sources/{source}.yaml")
    return found


def base_gold_shape() -> dict | None:
    """ops/gold_shape.yaml at the merge base with the pull request's base branch (changed_paths), or None."""
    base = f"origin/{os.environ.get('GITHUB_BASE_REF') or 'main'}"
    merge_base = git("merge-base", base, "HEAD")
    if merge_base.returncode:
        return None
    shown = git("show", f"{merge_base.stdout.strip()}:{GOLD_SHAPE.as_posix()}")
    return (yaml.safe_load(shown.stdout) or {}) if shown.returncode == 0 else None


FACT_FREQUENCIES = re.compile(r"\{%-?\s*set\s+fact_frequencies\s*=\s*\[([^\]]*)\]")


def fact_frequency_lists(files: list[Path], frequencies: list[str]) -> list[str]:
    """The data tests over the curated feed (poc_observations(); P4 PR 7, #3691) keep the rows of a frequency with a
    fact word in a Jinja list `fact_frequencies`: it lists exactly the codes of subject_fact_frequencies, the rows
    warehouse/facts.py places in a subject fact (dbt cannot read ops/gold_shape.yaml, and a shared macro would
    rebuild every model)."""
    problems = []
    for f in files:
        if f.parent != Path("warehouse/tests") or f.suffix != ".sql" or not (ROOT / f).is_file():
            continue
        for match in FACT_FREQUENCIES.finditer((ROOT / f).read_text(encoding="utf-8")):
            listed = re.findall(r"'([^']*)'", match.group(1))
            if sorted(listed) != sorted(frequencies) or len(set(listed)) != len(listed):
                problems.append(
                    f"{f}: fact_frequencies {listed} is not {GOLD_SHAPE} subject_fact_frequencies {frequencies}"
                )
    return problems


def gold_shape(files: list[Path]) -> list[str]:
    """No new Gold model of a shape the target model retires (#3604) and none outside the four table types of D55
    (#3674); the models of 8 Dec (D55: 10 Dec) are listed in ops/gold_shape.yaml and pass. The lists only shrink:
    a name on none of the base branch's lists fails."""
    spec = yaml.safe_load((ROOT / GOLD_SHAPE).read_text(encoding="utf-8"))
    grandfathered = spec["grandfathered"]
    why = {
        "metrics_models": "a new poc_metrics_* model; KPIs are semantic-layer measures (O55)",
        "frequency_facts": "a new generic fact_<frequency> model; facts are per subject area and frequency (O54)",
        "per_source_copies": "a copy of an existing table for another source, city or variant; extend the "
        "existing table with a source or area column instead",
        "entity_tables_without_identifier": "a Gold entity table without an official-identifier column in its "
        f"properties file (patterns in {GOLD_SHAPE})",
        "breakdown_json_columns": "breakdown_json or breakdown_label_json in a Gold model (properties file, or "
        "anywhere in the SQL: output, pass-through or input); use the combination dimension's breakdown_sk "
        "(P3, #3649); only the build stages of models/gold_stage keep the JSON",
        "subject_facts": 'a Gold fact model that is not a subject fact (P4, #3665; O54, docs/model.md "Grain and '
        'fact type")',
        "untyped": "a Gold table of none of the four types (fact_<subject>[_<part>][_<frequency>], dim_<conformed>, "
        "dim_<source>_<name>, bridge_<from>_<to>; the prefix poc_ is retired) or a per-block table outside the "
        f'fixed family (D55, #3674; docs/model.md "Gold structure and naming", lists in {GOLD_SHAPE}); a source '
        "whose data fits no type stays in Silver, waiting for modelling",
        "table_type": "a Gold model that does not declare the table type its name has (D55, #3674)",
        "seeds": "a new dbt seed (it builds into gold, and a code list is none of the four types): keep the list in "
        "an existing seed or seed_rows/ folder, or list it here with an orchestrator decision (D55, #3674)",
        "gold_lists": "a gold.* table in a source's `gold:` list of none of the four types, the source's per-block "
        f"family or a models/gold model (D55, #3674; lists in {GOLD_SHAPE})",
    }
    problems = []
    details: dict[str, str] = {}
    frequencies = spec.get("subject_fact_frequencies") or {}
    subjects = {row["subject_area"]: row for row in read_csv(SUBJECT_AREAS)}
    problems += fact_part_problems(subjects, sorted(frequencies.values(), key=len, reverse=True))
    problems += fact_frequency_lists(files, list(frequencies))
    violations = gold_shape_violations(files, spec["official_identifiers"], frequencies, details, spec)
    for rule, names in violations.items():
        listed = set(grandfathered.get(rule) or [])
        for name in sorted(names - listed):
            if name.startswith("observations.fact_"):
                where = f"warehouse/observations.py fact_names() {name.removeprefix('observations.')}"
            elif name.startswith("observations."):
                table = name.removeprefix("observations.")
                where = f"warehouse/observations.py TABLES[{table!r}] ({ENTITY_SQL}/gold_{table}.sql)"
            elif rule == "gold_lists":
                where = f"gold.{name}"
            elif rule == "seeds":
                where = f"warehouse/seeds/{name}.csv"
            else:
                where = f"{GOLD_MODELS}/{name}"
            detail = f": {details[name]}" if name in details else ""
            problems.append(f"{where}: {why[rule]}{detail}")
        for name in sorted(listed - names):  # a note: who repairs a model may leave the list alone
            print(f"note: {GOLD_SHAPE} grandfathered.{rule}: {name} no longer breaks the rule; remove it")
        targets = grandfathered.get(rule)
        if rule in ("untyped", "gold_lists", "seeds") and listed:  # D55: each names its target and phase
            if not isinstance(targets, dict):
                problems.append(f"{GOLD_SHAPE} grandfathered.{rule}: a mapping of name to its target and phase")
            else:
                problems += [
                    f"{GOLD_SHAPE} grandfathered.{rule}: {name} names no target and phase (P4 to P6)"
                    for name, target in sorted(targets.items())
                    if not re.search(r"\(P[4-6]\b", str(target or ""))
                ]
    base = base_gold_shape()
    if base is None and os.environ.get("GITHUB_BASE_REF"):  # in a pull request's check the base must be readable
        problems.append(
            f"{GOLD_SHAPE}: the base branch's copy could not be read (merge-base with origin/"
            f"{os.environ['GITHUB_BASE_REF']}), so the grandfathered lists cannot be compared; fetch the base"
        )
    elif base is None:
        print(f"note: {GOLD_SHAPE} base branch not found; the lists-only-shrink comparison is skipped", file=sys.stderr)
    for rule, names in ((base or {}).get("grandfathered") or {}).items():
        if rule in grandfathered:  # a list the base branch has does not grow (a new list starts on its branch)
            problems += [
                f"{GOLD_SHAPE} grandfathered.{rule}: {name} is not on the base branch's list; the lists only shrink: "
                "build the table in the target shape instead"
                for name in sorted(set(grandfathered.get(rule) or []) - set(names or []))
            ]
    return problems


CONFIG_LINE = re.compile(r"^\s*\{\{\s*config\(.*\)\s*\}\}\s*$")


def model_headers(files: list[Path]) -> list[str]:
    """Every dbt model starts with a header comment; every semantic model and metric has a description
    (docs/quality.md §4)."""
    problems = []
    for f in files:
        if f.suffix == ".sql" and f.parts[:2] == ("warehouse", "models"):
            lines = [
                line
                for line in (ROOT / f).read_text(encoding="utf-8").splitlines()
                if line.strip() and not CONFIG_LINE.match(line)
            ]
            if not lines or not lines[0].strip().startswith(("{#", "--")):
                problems.append(f"{f}: no header comment before the SQL")
        elif f.suffix == ".yml" and f.parts[:2] == ("warehouse", "semantic_models"):
            spec = yaml.safe_load((ROOT / f).read_text(encoding="utf-8")) or {}
            for item in [*(spec.get("semantic_models") or []), *(spec.get("metrics") or [])]:
                if not str(item.get("description") or "").strip():
                    problems.append(f"{f}: {item.get('name')} has no description")
    return problems


def module_docstrings(files: list[Path]) -> list[str]:
    """Every Python module except __init__.py has a module docstring (docs/quality.md §3)."""
    problems = []
    for f in files:
        if f.suffix != ".py" or f.name == "__init__.py":
            continue
        tree = ast.parse((ROOT / f).read_text(encoding="utf-8"))
        if ast.get_docstring(tree) is None:
            problems.append(f"{f}: no module docstring")
    return problems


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
