"""Rules about the register, the sources and what starts them.

Moved here from ops/repo_check.py by DOCS-001.
Holds, unchanged: SILVER_ALIAS, source_declarations, OPTIONAL_REF, OPTIONAL_PARENTS, GEOGRAPHY_CTES,
optional_parents, STATUSES, FAMILIES, REQUIRED, schedule_reasons, register, sql_code_cases, waiting_tests_cases,
SCHEDULER_WORKER, scheduler_worker.
"""

from __future__ import annotations

import csv
from pathlib import Path
import re
import tomllib

import yaml

from ops.checks.gold import GOLD_ALIAS, REGISTRATION, SOURCE_MACROS

ROOT = Path(__file__).resolve().parents[2]


def sql_code_cases() -> list[str]:
    """warehouse/changed.py reads shared SQL without comments and layout (sql_code) for the build fingerprint; a pair
    of texts that render different SQL but read the same would skip a needed rebuild and leave Gold stale. Asserts
    the cases listed next to sql_code(): SQL_CODE_DIFFER read differently, SQL_CODE_SAME the same, SQL_CODE_NONE
    as None (the file counts by its bytes)."""
    from warehouse import changed

    def reading(text: str) -> str:
        code = changed.sql_code(text)
        return "bytes:" + text if code is None else code

    problems = []
    for one, other in changed.SQL_CODE_DIFFER:
        if reading(one) == reading(other):
            problems.append(f"warehouse/changed.py: sql_code() reads {one!r} and {other!r} the same")
    for one, other in changed.SQL_CODE_SAME:
        if changed.sql_code(one) is None or changed.sql_code(one) != changed.sql_code(other):
            problems.append(f"warehouse/changed.py: sql_code() reads {one!r} and {other!r} differently")
    for text in changed.SQL_CODE_NONE:
        if changed.sql_code(text) is not None:
            problems.append(f"warehouse/changed.py: sql_code() must read {text!r} as None (count the bytes)")
    return problems


def waiting_tests_cases() -> list[str]:
    """warehouse/changed.py waiting_tests() picks the data tests the changed-only build leaves out while models wait;
    one held back wrongly drops a Gold gate from every build (P4 PR 7 review, #3691), one let through wrongly runs
    against a table that does not exist (#2948). Asserts the cases listed next to it (WAITING_TESTS_CASES)."""
    from warehouse import changed

    problems = []
    for meta, waiting, expected in changed.WAITING_TESTS_CASES:
        got = sorted(changed.waiting_tests(meta, waiting).values())
        if got != sorted(expected):
            problems.append(
                f"warehouse/changed.py: waiting_tests() with {waiting} holds back {got}, not {sorted(expected)}"
            )
    return problems


SILVER_ALIAS = GOLD_ALIAS


def named_by_loader(files: list[Path], table: str) -> bool:
    """Whether a program of ingestion/to_bronze/ names this Bronze table (`bronze.<name>`)."""
    word = re.compile(rf"\b{re.escape(table.partition('.')[2])}\b")
    return any(
        f.parts[:2] == ("ingestion", "to_bronze")
        and f.suffix == ".py"
        and (ROOT / f).exists()
        and word.search((ROOT / f).read_text(encoding="utf-8"))
        for f in files
    )


def source_declarations(files: list[Path]) -> list[str]:
    """A source is declared in every place that reads it (docs/source-registration.md): each table of a
    source's `bronze:` is a dbt source table in warehouse/models/bronze/*.yml (so lineage starts at Bronze),
    declared once (a table that no loader names yet is only noted: the settings come first); and each dbt
    Silver model is in the `silver:` list of exactly one source (a Gold table may be shared by a family, as
    gold.build_public_finance is). The source.csv and licence.csv rows are checked
    by `register`, the Gold list and row ceilings by `gold_list` and `full_rebuild`, the Gold block by
    `gold_blocks`."""
    from warehouse import declared

    sources = declared.sources()
    problems = []
    dbt_tables: dict[str, list[str]] = {}
    for f in files:
        if f.parts[:3] == ("warehouse", "models", "bronze") and f.suffix in (".yml", ".yaml") and (ROOT / f).exists():
            for block in (yaml.safe_load((ROOT / f).read_text()) or {}).get("sources") or []:
                for table in block.get("tables") or []:
                    name = f"{block.get('schema', block['name'])}.{table.get('identifier') or table['name']}"
                    dbt_tables.setdefault(name, []).append(f"{f.name}: {block['name']}")
    problems += [
        f"dbt source table {name} is declared twice ({', '.join(where)})"
        for name, where in sorted(dbt_tables.items())
        if len(where) > 1
    ]
    silver_models = {}
    for f in files:
        if f.parts[:3] == ("warehouse", "models", "silver") and f.suffix in (".sql", ".py") and (ROOT / f).exists():
            alias = SILVER_ALIAS.search((ROOT / f).read_text())
            silver_models["silver." + (alias.group(1) if alias else f.stem)] = f
    owners: dict[str, list[str]] = {}
    for source, config in sources.items():
        for name in config.get("bronze") or []:
            if name not in dbt_tables and not named_by_loader(files, name):
                print(f"note: {source}: {name} is in the settings, no loader names it yet")
            elif name not in dbt_tables:
                problems.append(
                    f"{source}: {name} is in ingestion/sources/{source}.yaml but is not a dbt source table: add it "
                    f"to warehouse/models/bronze/{source}.yml"
                )
        for name in config.get("silver") or []:
            owners.setdefault(name, []).append(source)
    problems += [
        f"{name} is listed by more than one source ({', '.join(where)})"
        for name, where in sorted(owners.items())
        if len(where) > 1
    ]
    problems += [
        f"{f}: Silver model {name} is in no source's `silver:` list (ingestion/sources/<source>.yaml)"
        for name, f in sorted(silver_models.items())
        if name not in owners
    ]
    return problems


OPTIONAL_REF = re.compile(r"poc_optional_ref\(\s*['\"](\w+)['\"]")

OPTIONAL_PARENTS = re.compile(r"['\"]optional_parents['\"]\s*:\s*\[(.*?)\]", re.S)

GEOGRAPHY_CTES = re.compile(r"\bpoc_geography_ctes\(")


def optional_parents(files: list[Path]) -> list[str]:
    """A model reads a table through `poc_optional_ref('<model>', …)` exactly when it lists that model in its
    config meta `optional_parents`: warehouse/changed.py plans by the list (the model does not wait for those
    parents), the macro reads by the call (an empty relation while the parent waits). A model that places the
    per-source geography CTEs (`poc_geography_ctes()`, docs/source-registration.md) reads the calls in every
    `poc_geography__<source>()` macro too. A per-source macro file calls poc_optional_ref only inside its geography
    macro, the one place a model's list covers."""
    problems = []
    geography_reads = set()
    for f in files:
        if f.parent != SOURCE_MACROS or f.suffix != ".sql" or not (ROOT / f).exists():
            continue
        text = (ROOT / f).read_text()
        inside = [body for kind, _, body in REGISTRATION.findall(text) if kind == "geography"]
        geography_reads |= {m for body in inside for m in OPTIONAL_REF.findall(body)}
        if len(OPTIONAL_REF.findall(text)) != sum(len(OPTIONAL_REF.findall(body)) for body in inside):
            problems.append(f"{f}: poc_optional_ref outside poc_geography__{f.stem}() (no model lists it)")
    for f in files:
        if f.parts[:2] != ("warehouse", "models") or f.suffix != ".sql" or not (ROOT / f).exists():
            continue
        text = (ROOT / f).read_text()
        read = set(OPTIONAL_REF.findall(text)) | (geography_reads if GEOGRAPHY_CTES.search(text) else set())
        declared = OPTIONAL_PARENTS.search(text)
        listed = set(re.findall(r"['\"](\w+)['\"]", declared.group(1))) if declared else set()
        problems += [f"{f.stem}: poc_optional_ref('{m}') but not in meta optional_parents" for m in read - listed]
        problems += [f"{f.stem}: {m} in meta optional_parents but not read by poc_optional_ref" for m in listed - read]
    return sorted(problems)


SCHEDULER_WORKER = Path("ops/scheduler_worker/wrangler.toml")


def scheduler_worker(dispatch_run: str) -> list[str]:
    """The external scheduler clock (#802) dispatches a Pipeline run that exists and starts the scheduler."""
    worker = tomllib.loads((ROOT / SCHEDULER_WORKER).read_text())["vars"]
    workflow = ROOT / ".github/workflows" / worker["WORKFLOW"]
    if not workflow.exists():
        return [f"{SCHEDULER_WORKER}: no workflow {worker['WORKFLOW']}"]
    triggers = yaml.safe_load(workflow.read_text())
    inputs = (triggers.get("on") or triggers.get(True))["workflow_dispatch"]["inputs"]
    problems = []
    if worker["RUN"] != dispatch_run or worker["RUN"] not in inputs["run"]["options"]:
        problems.append(f"{SCHEDULER_WORKER}: RUN {worker['RUN']!r} is not the scheduler dispatch {dispatch_run!r}")
    if worker["SOURCE"] != "platform" and not (ROOT / "ingestion/sources" / f"{worker['SOURCE']}.yaml").exists():
        problems.append(f"{SCHEDULER_WORKER}: SOURCE {worker['SOURCE']!r} is not a Pipeline source")
    if inputs["source"].get("type") != "string" or "options" in inputs["source"]:
        problems.append(
            f"{worker['WORKFLOW']}: the `source` input is free text checked by the plan job, not a choice list "
            "(a list needs a line per source; docs/source-registration.md)"
        )
    if worker["REF"] != "main":
        problems.append(f"{SCHEDULER_WORKER}: REF must be main (scheduler dispatches count only on main)")
    return problems


# Only the owner's decisions are typed; ops/source_status.py works out the stage of an approved entry (#3709).
STATUSES = {"registered", "reviewing", "approved", "parked"}

FAMILIES = set("ABCDEFGHIJK")

REQUIRED = ("family", "kpi", "short_name", "domains")


def schedule_reasons(entries: list[dict]) -> list[str]:
    """A declaration without a schedule says why in a comment at its `schedule:` line; a parked source has none."""
    problems = []
    for path in sorted((ROOT / "ingestion/sources").glob("*.yaml")):
        lines = path.read_text(encoding="utf-8").splitlines()
        schedule = (yaml.safe_load("\n".join(lines)).get("extraction") or {}).get("schedule")
        statuses = {e.get("status") for e in entries if e.get("source_system") == path.stem}
        if schedule:
            if statuses == {"parked"}:
                problems.append(f"sources: {path.stem}: every register entry is parked, remove the schedule")
            continue
        at = next((i for i, line in enumerate(lines) if line.lstrip().startswith("schedule:")), None)
        if at is None or not ("#" in lines[at] or lines[at - 1].lstrip().startswith("#")):
            problems.append(f"sources: {path.stem}: no schedule, state why in a comment at `schedule:`")
    return problems


def register(files: list[Path]) -> list[str]:
    """The source register (ingestion/register/<id lower>.yaml, one file per entry) and the declarations agree."""
    from ingestion.common import register as source_register

    problems = []
    if (ROOT / "ingestion/register.yaml").exists():
        problems.append(
            "register: ingestion/register.yaml is retired (D42); each entry is its own file "
            "ingestion/register/<id lower>.yaml"
        )
    entries = []
    for path in source_register.files(ROOT):
        entry = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(entry, dict):
            problems.append(f"register: {path.relative_to(ROOT)}: one entry (a mapping) per file")
            continue
        if path.stem != str(entry.get("id", "")).lower():
            problems.append(
                f"register: {path.relative_to(ROOT)}: id {entry.get('id')!r}, the file is named {path.stem}"
            )
        entries.append(entry)
    ids = [e.get("id") for e in entries]
    problems += [f"register: duplicate id {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    problems += [
        f"register: {e.get('id')}: status {e.get('status')!r}" for e in entries if e.get("status") not in STATUSES
    ]
    problems += [f"register: {e.get('id')}: missing {f}" for e in entries for f in REQUIRED if f not in e]
    # A review that approves an entry records the terms after `Terms:`; its review issues are closed on it.
    problems += [
        f"register: {e.get('id')}: status approved needs licence.notes with 'Terms:' (stages.yaml, stage 1)"
        for e in entries
        if e.get("status") == "approved" and "Terms:" not in str((e.get("licence") or {}).get("notes") or "")
    ]
    # Source-definition requirements (#3710): the terms record on every onboarded source, a reason on every parked
    # entry, no schedule for a source that is parked, and a stated reason where there is no schedule.
    problems += [
        f"register: {e.get('id')}: an onboarded source needs licence.notes starting with 'Terms:'"
        for e in entries
        if e.get("status") == "approved"
        and e.get("source_system")
        and not str((e.get("licence") or {}).get("notes") or "").startswith("Terms:")
    ]
    problems += [
        f"register: {e.get('id')}: parked needs the reason in research.blockers"
        for e in entries
        if e.get("status") == "parked" and not (e.get("research") or {}).get("blockers")
    ]
    problems += schedule_reasons(entries)
    # One licence record: warehouse source.csv / licence.csv (#3708). The register keeps the evidence in notes.
    problems += [
        f"register: {e.get('id')}: licence.status is not recorded here (source.csv licence_key is the record)"
        for e in entries
        if "status" in (e.get("licence") or {})
    ]
    problems += [
        f"register: {e.get('id')}: family {e.get('family')!r}" for e in entries if e.get("family") not in FAMILIES
    ]
    problems += [
        f"register: {e.get('id')}: kpi {e.get('kpi')!r}" for e in entries if not isinstance(e.get("kpi"), bool)
    ]
    problems += [
        f"register: {e.get('id')}: short_name {e.get('short_name')!r}"
        for e in entries
        if "short_name" in e and not (isinstance(e["short_name"], str) and 0 < len(e["short_name"]) <= 40)
    ]
    # domains: the entry's top-level domains of warehouse/seeds/domain.csv (#1095), not free text.
    domain_keys = {
        r["domain_key"]
        for r in csv.DictReader((ROOT / "warehouse/seeds/domain.csv").open(encoding="utf-8"))
        if r["level"] == "domain"
    }
    problems += [
        f"register: {e.get('id')}: domains {e.get('domains')!r}: a non-empty list of the domain keys "
        f"{', '.join(sorted(domain_keys))}, each once"
        for e in entries
        if "domains" in e
        and not (
            isinstance(e["domains"], list)
            and e["domains"]
            and len(set(e["domains"])) == len(e["domains"])
            and set(e["domains"]) <= domain_keys
        )
    ]
    linked = {e["source_system"] for e in entries if e.get("source_system")}
    declared = {f.stem for f in files if f.parent == Path("ingestion/sources") and f.suffix == ".yaml"}
    problems += [f"register: source_system {s} has no ingestion/sources/{s}.yaml" for s in sorted(linked - declared)]
    problems += [f"register: ingestion/sources/{s}.yaml is not in the register" for s in sorted(declared - linked)]
    from warehouse import seed_rows

    licences = {r["licence_key"] for r in seed_rows.rows("licence")}
    rows = seed_rows.rows("source")
    # One source system may serve several register entries (news feeds: one entry per outlet, docs/topics.md);
    # source.csv names one of them.
    by_system: dict[str, set[str]] = {}
    for e in entries:
        if e.get("source_system"):
            by_system.setdefault(e["source_system"], set()).add(e.get("id"))
    problems += [
        f"register: source.csv {r['source_key']}: register_id {r['register_id']}"
        f" is not one of {sorted(by_system.get(r['source_key'], set()))}"
        for r in rows
        if r["register_id"] not in by_system.get(r["source_key"], set())
    ]
    problems += [
        f"register: source_system {s} has no row in source.csv"
        for s in sorted(linked - {r["source_key"] for r in rows})
    ]
    problems += [
        f"register: source.csv {r['source_key']}: licence_key {r['licence_key']} is not in licence.csv"
        for r in rows
        if r["licence_key"] not in licences
    ]
    return problems
