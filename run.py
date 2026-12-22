"""Pipeline entry point: plan a run, or execute one activity for one source.

    python run.py plan --source eurostat --run "full dataflow: landing → bronze → silver → gold → portal"
    python run.py activity --source eurostat --activity landing.extract [--filter ...]
    python run.py schedule [--check]    start the declared runs that are due (scheduled trigger, twice an hour);
                                        --check validates the source declarations and schedules;
                                        --next prints each scheduled source's next run (UTC)

A run is an ordered list of activities (RUNS). An activity is allowed only when it is
implemented and authorized:
  implemented  ingestion/to_landing/<source>/__init__.py (landing.inspect/extract/verify), or the
               shared pattern named by extraction.kind (bulk_file: ingestion/to_landing/patterns/)
               ingestion/to_bronze/<source>/__init__.py (bronze.*, landing.archive)
               PLATFORM_ACTIVITIES below (silver_gold.build, gold.facts, gold.publish, serving.refresh_index), and
               gold.observations of source platform: the Pipeline runs it once per source (observation_sources)
               warehouse/entity/gold_<source>_build.sql (gold.observations: the source's per-block Gold
               build stage, run by warehouse/observations.py; docs/gold-coverage.md, D35)
  authorized   ingestion/sources/<source>.yaml "activities";
               warehouse/warehouse.yaml and portal/portal.yaml for platform activities
Activities are idempotent, so a scheduled run and a manual run are the same thing and a
failed run resumes.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import importlib
import json
from pathlib import Path
import re
import sys
import traceback

import yaml

from warehouse.declared import GOLD_NAMESPACES

ROOT = Path(__file__).resolve().parent
SOURCES = ROOT / "ingestion" / "sources"
PLATFORM_CONFIG = (ROOT / "warehouse" / "warehouse.yaml", ROOT / "portal" / "portal.yaml")

# Activity order is the dataflow order; the workflow has one job per activity.
ORDER = (
    "landing.inspect",
    "landing.extract",
    "landing.verify",
    "bronze.load",
    "bronze.verify",
    "landing.archive",
    "archive.prune",
    "silver_gold.build",
    "gold.facts",
    "gold.publish",
    "serving.refresh_index",
    "gold.observations",
)
WRITES = {
    "landing.extract",
    "bronze.load",
    "landing.archive",
    "archive.prune",
    "silver_gold.build",
    "gold.facts",
    "gold.publish",
    "gold.observations",
}

# The full dataflow of a source ends with Silver (orchestrator order of 25 Nov, #3133: R2 Data Catalog operations):
# the model build, the published files, the per-block Gold load and the portal index are platform runs, scheduled
# once a week in warehouse/warehouse.yaml (O46). Its name is kept so the declared schedules and run history still match.
SOURCE_DATAFLOW = "full dataflow: landing → bronze → silver → gold → portal"
MODELS_RUN = "silver/gold: build models"
MODELS_AND_OBSERVATIONS_RUN = "silver/gold: build models, then gold observations"
RUNS = {
    "landing: inspect": ["landing.inspect"],
    "landing: extract": ["landing.extract"],
    "landing: verify": ["landing.verify"],
    "bronze: load": ["bronze.load"],
    "bronze: verify": ["bronze.verify"],
    "archive: move Bronze-loaded Landing": ["landing.archive"],
    "archive: apply retention": ["archive.prune"],
    SOURCE_DATAFLOW: [
        "landing.inspect",
        "landing.extract",
        "landing.verify",
        "bronze.load",
        "bronze.verify",
        "landing.archive",
        "archive.prune",
    ],
    # Platform: the changed-only model build of every source whose inputs changed since the last build, the curated
    # feed of the subject facts (gold.facts, P4 #3665), the published files, then the portal index; the weekly run
    # (O46) also continues every source's per-block Gold load.
    MODELS_RUN: ["silver_gold.build", "gold.facts", "gold.publish", "serving.refresh_index"],
    MODELS_AND_OBSERVATIONS_RUN: [
        "silver_gold.build",
        "gold.facts",
        "gold.publish",
        "serving.refresh_index",
        "gold.observations",
    ],
    "gold: facts": ["gold.facts"],
    "gold: publish": ["gold.publish"],
    "gold: observations": ["gold.observations"],
    "serving: refresh portal index": ["serving.refresh_index"],
}


@dataclass
class Params:
    filter: str = ""
    max_items: int = 0
    parallel_jobs: int = 1
    job_index: int = 0
    parallel_downloads: int = 4
    budget_minutes: float = 300.0


def _refresh_index(p: Params) -> int:
    from portal import publish_index

    return publish_index.main() or 0


def _publish(p: Params) -> int:
    from warehouse import publish

    publish.main()
    return 0


def _observations(source: str, p: Params) -> int:
    """gold.observations: the source's per-block Gold load (docs/gold-coverage.md, D35). The filter names
    blocks (ids or globs; `*` = every block); without one the run only continues a load already started. The
    budget leaves 15 minutes of the job for the last commits and the annotations."""
    from warehouse import observations

    return observations.activity(source, p.budget_minutes - 15, p.filter)


def _facts(p: Params) -> int:
    """gold.facts: the curated feed of the subject facts (warehouse/facts.py, P4 #3665 choice 7), after the model
    build and before gold.publish. The filter names block models (globs; empty or `*` = every registered block whose
    recipe changed). The budget leaves 15 minutes of the job for the last commits and the annotation."""
    from warehouse import facts

    return facts.activity(p.budget_minutes - 15, p.filter)


def _build(p: Params) -> int:
    from warehouse import build

    return build.main(p.filter)


def _per_source(p: Params) -> int:
    raise SystemExit(
        "gold.observations of source platform runs once per source: the Pipeline job takes the sources from the "
        "plan (observation_sources) and runs `run.py activity --source <source> --activity gold.observations`"
    )


def observation_sources(config: dict) -> list[str]:
    """The sources whose per-block Gold load the platform run continues: a build stage and the authorization."""
    return [
        s
        for s in sorted(config["sources"])
        if "gold.observations" in authorized(config, s) and "gold.observations" in implemented(s)
    ]


# Activities of source `platform` only; a data source's run never contains them.
PLATFORM_ACTIVITIES = {
    "silver_gold.build": _build,
    "gold.facts": _facts,
    "gold.publish": _publish,
    "serving.refresh_index": _refresh_index,
}


def load_config() -> dict:
    sources = {path.stem: yaml.safe_load(path.read_text()) for path in sorted(SOURCES.glob("*.yaml"))}
    platform = [a for path in PLATFORM_CONFIG for a in (yaml.safe_load(path.read_text()).get("activities") or [])]
    schedule = [e for path in PLATFORM_CONFIG for e in (yaml.safe_load(path.read_text()).get("schedule") or [])]
    return {"sources": sources, "platform": {"activities": platform, "schedule": schedule}}


SOURCE_KEYS = {
    "bronze_latest_only",
    "reads_pages",
    "refresh",
    "source_system",
    "description",
    "extraction",
    "landing",
    "archive_policy",
    "archive_folder",
    "bronze",
    "silver",
    "gold",
    "gold_observations",  # per-block Gold entry (warehouse/observations.py, docs/gold-coverage.md)
    "full_rebuild",
    "legacy_tables",
    "activities",
}
RESERVED_IDS = ("platform", "scheduler")  # Pipeline names that are not sources
EXTRACTION_KEYS = {"initial", "production", "incremental_policy", "schedule", "kind", "bulk_file", "excluded"}
KINDS = {"bulk_file"}  # implemented shared patterns (docs/landing.md, common ingestion framework)


# What a Landing package that reads web pages uses; `url_from.page` says the same of a bulk_file declaration.
PAGE_READER = re.compile(r"HTMLParser|page_links|report_lists|gus_publications|href=")


def reads_pages(source: str, cfg: dict) -> bool:
    files = ((cfg.get("extraction") or {}).get("bulk_file") or {}).get("files") or []
    package = ROOT / "ingestion" / "to_landing" / source
    return any("page" in (f.get("url_from") or {}) for f in files) or any(
        PAGE_READER.search(path.read_text(encoding="utf-8")) for path in package.rglob("*.py")
    )


def config_problems(config: dict) -> list[str]:
    """Problems with the source declarations (one documented key set; docs/operating.md)."""
    problems = []
    for source, cfg in config["sources"].items():
        cfg = cfg or {}
        unknown = set(cfg) - SOURCE_KEYS
        missing = {"source_system", "description", "landing", "bronze", "activities"} - set(cfg)
        if unknown:
            problems.append(f"{source}: unknown keys {sorted(unknown)}")
        if missing:
            problems.append(f"{source}: missing keys {sorted(missing)}")
        if reads_pages(source, cfg) and not cfg.get("reads_pages"):
            problems.append(f"{source}: it reads web pages, so it declares reads_pages: true (robots.txt, #3716)")
        if cfg.get("source_system") != source:
            problems.append(f"{source}: source_system must equal the file name")
        if source in RESERVED_IDS or not source.replace("_", "").isalnum() or source != source.lower():
            # The Pipeline's `source` input is free text and names the concurrency group (pipeline.yml).
            problems.append(f"{source}: a source id is lower-case letters, digits and _ and not one of {RESERVED_IDS}")
        kind = (cfg.get("extraction") or {}).get("kind")
        if kind is not None and kind not in KINDS:
            problems.append(f"{source}: extraction.kind {kind!r} is not an implemented pattern {sorted(KINDS)}")
        if kind == "bulk_file":
            files = ((cfg["extraction"].get("bulk_file") or {}).get("files")) or []
            if not files or any(
                "entity" not in f or sum(k in f for k in ("url", "url_from", "manual")) != 1 for f in files
            ):
                problems.append(
                    f"{source}: extraction.bulk_file.files needs entity and one of url, url_from, manual for each file"
                )
            for f in files:
                if "manual" in f and (
                    not isinstance(f["manual"], str)
                    or not f["manual"].strip()
                    or "/" in f["manual"]
                    or {"years", "url_date", "probe", "version"} & set(f)
                ):  # D43: a file-name pattern inside 01_landing/<source>/manual/<date>/; the version is the date
                    problems.append(
                        f"{source}: {f.get('entity')}: manual is a file-name pattern (no /) and takes no years, "
                        "url_date, probe or version"
                    )
                url_from = f.get("url_from")
                if url_from is not None and (
                    not isinstance(url_from, dict)
                    or not {"page", "pattern"} <= set(url_from)
                    or url_from.get("pick", "first") not in {"first", "last"}
                ):
                    problems.append(
                        f"{source}: {f.get('entity')}: url_from needs page and pattern (pick: first or last)"
                    )
                if f.get("format", "raw") not in {"zip", "gzip", "7z", "json", "raw"}:
                    problems.append(f"{source}: {f.get('entity')}: format must be zip, gzip, 7z, json or raw")
                if f.get("url_date") and "{date}" not in str(f.get("url")):
                    problems.append(f"{source}: {f.get('entity')}: url_date needs {{date}} in the url")
                if f.get("version", "last_modified") not in {"last_modified", "ingested"}:
                    problems.append(f"{source}: {f.get('entity')}: version must be last_modified or ingested")
                if f.get("probe", "head") not in {"head", "get"}:  # bulk_file.PROBES
                    problems.append(f"{source}: {f.get('entity')}: probe must be head or get")
        for item in (cfg.get("extraction") or {}).get("excluded") or []:
            if not isinstance(item, dict) or item.get("id") is None or not item.get("reason"):
                problems.append(f"{source}: extraction.excluded entries need an id and a reason: {item}")
        if set(cfg.get("extraction") or {}) - EXTRACTION_KEYS:
            problems.append(f"{source}: unknown extraction keys {sorted(set(cfg['extraction']) - EXTRACTION_KEYS)}")
        for layer in ("bronze", "silver", "gold"):
            namespaces = GOLD_NAMESPACES if layer == "gold" else (layer,)
            bad = [t for t in cfg.get(layer) or [] if not str(t).startswith(tuple(f"{n}." for n in namespaces))]
            if bad:
                problems.append(f"{source}: {layer} lists tables of another layer: {bad}")
        refresh = cfg.get("refresh") if isinstance(cfg.get("refresh"), dict) else {}
        if "bronze.load" in (cfg.get("activities") or []):
            # Owner decision 20 Oct (#875): every loaded source declares its refresh policy for all layers;
            # D32: Claude decides it per source.
            if refresh.get("mode") not in {"incremental", "full"} or not refresh.get("decided"):
                problems.append(f"{source}: refresh needs mode (incremental|full) and decided (D32 + source PR/issue)")
            entities = Path(__file__).parent / "ingestion" / "to_bronze" / source / "entities.py"
            if refresh.get("mode") == "incremental" and (not refresh.get("unit") or not entities.exists()):
                problems.append(
                    f"{source}: incremental refresh needs unit and an entity loader (to_bronze/{source}/entities.py)"
                )
            if refresh.get("mode") == "full" and entities.exists():
                problems.append(f"{source}: has an entity loader but declares full refresh")
        if "bronze.load" in (cfg.get("activities") or []):
            policy = cfg.get("archive_policy") or {}
            if not {"move", "retention"} <= set(policy):
                problems.append(f"{source}: bronze.load needs archive_policy with move and retention")
            if not any(str(t).endswith("rejected_files") for t in cfg.get("bronze") or []):
                problems.append(f"{source}: bronze.load needs a *_rejected_files table in bronze")
            problems += _version_policy_problems(source, cfg)
    return problems


def _version_policy_problems(source: str, cfg: dict) -> list[str]:
    """Bronze keeps one version or every copy, and the declaration says which (#3498). `bronze.verify`
    (ingestion/common/lineage.py) gates latest-only exactly for the sources declaring `bronze_latest_only: true`, whose
    loads prune superseded versions. So a loader that keeps every copy (`all_versions=True`) must not declare it (the
    prune would delete the history), and a loaded source that does not declare it must keep every copy or replace
    whole entities (`entities.verify`); otherwise superseded versions would pile up unchecked."""
    code = "".join(p.read_text() for p in sorted((ROOT / "ingestion" / "to_bronze" / source).glob("*.py")))
    keeps_all = "all_versions=True" in code.replace(" ", "")
    latest_only = bool(cfg.get("bronze_latest_only"))
    if keeps_all and latest_only:
        return [f"{source}: its Bronze load keeps every copy (all_versions=True) but declares bronze_latest_only: true"]
    if not keeps_all and not latest_only and "entities.verify" not in code:
        return [
            f"{source}: declare bronze_latest_only: true, or load every copy (all_versions=True) if Bronze is meant "
            "to keep the history"
        ]
    return []


def _bulk_file():
    """The bulk_file pattern, imported when an activity runs: the scheduler job installs only pyyaml and requests."""
    from ingestion.to_landing.patterns import bulk_file

    return bulk_file


def implemented(source: str) -> dict:
    if source == "platform":
        return {**PLATFORM_ACTIVITIES, "gold.observations": _per_source}
    code = {}
    kind = ((yaml.safe_load((SOURCES / f"{source}.yaml").read_text()) or {}).get("extraction") or {}).get("kind")
    if kind == "bulk_file":  # common ingestion framework (docs/landing.md): no source package needed
        code.update(
            {
                f"landing.{name}": (lambda p, mode=mode: _bulk_file().main(source, mode))
                for name, mode in (("inspect", "inspect"), ("extract", "load"), ("verify", "verify"))
            }
        )
    for package in ("ingestion.to_landing", "ingestion.to_bronze"):
        try:
            module = importlib.import_module(f"{package}.{source}")
        except ModuleNotFoundError as error:
            if error.name != f"{package}.{source}":
                raise
            continue
        code.update(module.ACTIVITIES)
    if (ROOT / "warehouse" / "entity" / f"gold_{source}_build.sql").exists():  # a per-block Gold build stage
        code["gold.observations"] = lambda p: _observations(source, p)
    declared = (yaml.safe_load((SOURCES / f"{source}.yaml").read_text()) or {}).get("bronze_latest_only")
    if "bronze.load" in code and declared:  # latest version only (#845): a load replaces superseded versions
        code["bronze.load"] = lambda p, load=code["bronze.load"]: _load_latest_only(source, load, p)
    return code


def _load_latest_only(source: str, load, p) -> int:
    """Run the source's Bronze load, then remove superseded versions from its Bronze tables."""
    status = load(p)
    if status == 0:
        from ingestion.common.latest import prune
        from ingestion.common.report import annotate

        annotate("notice", f"{source} Bronze latest only", prune(source, apply=True))
    return status


def authorized(config: dict, source: str) -> list[str]:
    entry = config["platform"] if source == "platform" else config["sources"][source]
    return list(entry.get("activities") or [])


def plan(source: str, run: str, config: dict) -> list[str]:
    if source != "platform" and source not in config["sources"]:
        raise SystemExit(f"unknown source {source!r}; sources: {sorted(config['sources'])}")
    if run not in RUNS:
        raise SystemExit(f"unknown run {run!r}")
    activities = list(RUNS[run])
    if source != "platform" and run == SOURCE_DATAFLOW:
        # A source's full dataflow is the steps that source has (GUS BDL: no landing.verify, archive.prune yet). It
        # ends with Silver: Gold, the published files and the portal index are the platform's runs (#3133).
        activities = [a for a in activities if a in authorized(config, source)]
    if source == "platform" and not set(activities) <= set(implemented("platform")):
        raise SystemExit("landing and bronze runs use a data source, not 'platform'")
    if source != "platform" and set(activities) & set(PLATFORM_ACTIVITIES):
        raise SystemExit("silver/gold, publish and serving runs use source 'platform'")
    code, allowed = implemented(source), authorized(config, source)
    refused = [a for a in activities if a not in code or a not in allowed]
    if refused:
        raise SystemExit(
            f"{source}: {', '.join(refused)} not available (implemented: {sorted(code)}; authorized: {allowed})"
        )
    return sorted(activities, key=ORDER.index)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p_plan = sub.add_parser("plan", help="print the activities of a run as JSON")
    p_plan.add_argument("--source", required=True)
    p_plan.add_argument("--run", required=True)
    p_plan.add_argument("--parallel-jobs", type=int, default=1)
    p_act = sub.add_parser("activity", help="execute one activity")
    p_act.add_argument("--source", required=True)
    p_act.add_argument("--activity", required=True, choices=ORDER)
    p_act.add_argument("--filter", default="")
    p_act.add_argument("--max-items", type=int, default=0)
    p_act.add_argument("--parallel-jobs", type=int, default=1)
    p_act.add_argument("--job-index", type=int, default=0)
    p_act.add_argument("--parallel-downloads", type=int, default=4)
    p_act.add_argument("--budget-minutes", type=float, default=300.0)
    p_sched = sub.add_parser("schedule", help="dispatch the declared runs that are due")
    p_sched.add_argument("--check", action="store_true", help="only validate the declared schedules")
    p_sched.add_argument("--next", action="store_true", help="print each source's next scheduled run")
    args = parser.parse_args(argv)
    config = load_config()

    if args.command == "schedule":
        from ingestion.common import scheduler

        if args.next:
            from datetime import UTC, datetime

            now = datetime.now(UTC)
            print(json.dumps({"now": now.strftime("%Y-%m-%dT%H:%MZ"), "next": scheduler.next_runs(config, now)}))
            return 0
        if args.check:
            problems = config_problems(config) + scheduler.validate(config, plan)
            print(json.dumps({"schedules": len(scheduler.entries(config)), "problems": problems}))
            return 1 if problems else 0
        return scheduler.main(config, plan)

    if args.command == "plan":
        if not 1 <= args.parallel_jobs <= 8:
            parser.error("parallel jobs must be 1-8")
        steps = plan(args.source, args.run, config)
        # The per-block Gold load: the source itself, or every source with one in a platform run.
        observation = [] if "gold.observations" not in steps else [args.source]
        if observation == ["platform"]:
            observation = observation_sources(config) or ["platform"]
        print(
            json.dumps(
                {
                    "activities": steps,
                    "extract_matrix": list(range(args.parallel_jobs)),
                    "observation_sources": observation or ["none"],
                }
            )
        )
        return 0

    # Platform activities run only in a platform run; data-source activities must be authorized for that source.
    if args.source == "platform":
        if args.activity not in authorized(config, "platform"):
            parser.error(f"{args.activity} is not authorized for platform")
        if args.activity not in implemented("platform"):
            parser.error(f"{args.activity} is not a platform activity")
        func = implemented("platform")[args.activity]
    else:
        if args.source not in config["sources"]:
            parser.error(f"unknown data source {args.source!r}")
        if args.activity not in authorized(config, args.source):
            parser.error(f"{args.activity} is not authorized for {args.source} (ingestion/sources/{args.source}.yaml)")
        code = implemented(args.source)
        if args.activity not in code:
            parser.error(f"{args.activity} is not implemented for {args.source}")
        func = code[args.activity]
    params = Params(
        args.filter, args.max_items, args.parallel_jobs, args.job_index, args.parallel_downloads, args.budget_minutes
    )
    print(json.dumps({"pipeline": args.source, "activity": args.activity, **vars(params)}), flush=True)
    from ingestion.common import catalog_budget

    # R2 Data Catalog budget (#3695): the activity's ceiling, and a refusal near the cycle's free million.
    if not catalog_budget.guard(args.source, args.activity):
        return 3
    declared = config["sources"].get(args.source) or {}
    if args.activity.startswith("landing.") and declared.get("reads_pages"):
        from ingestion.common import robots

        robots.enforce()
    try:
        return int(func(params) or 0)
    except (Exception, SystemExit) as error:
        if isinstance(error, SystemExit) and error.code in (None, 0):
            raise
        _annotate_crash(args.source, args.activity, error)
        raise
    finally:
        _annotate_throttling(args.source, args.activity)


RECEIPTS_REPORTED = 1000  # receipt reads in one activity at or above which the counts are annotated


def _annotate_throttling(source: str, activity: str) -> None:
    """Storage requests R2 throttled in this activity (#2985): a notice when every one went through
    after waiting, a warning when one was given up. Nothing when no request was throttled. Then the R2 Data
    Catalog requests the activity sent, pyiceberg and DuckDB by kind, also added to the cycle's budget (#3695), and
    the Landing receipts read from R2 and from memory, for an activity that read many (#3133)."""
    r2 = sys.modules.get("ingestion.common.r2")
    report = r2.THROTTLE.report() if r2 else {}
    if report:
        from ingestion.common.report import annotate

        annotate("warning" if report["gave_up"] else "notice", f"{source} {activity} storage throttling", report)
    if r2:  # R2 Data Catalog requests of this activity, pyiceberg and DuckDB (#3133, #3695), added to the budget
        from ingestion.common import catalog_budget

        catalog_budget.annotate_counts(source, activity)
        catalog_budget.finish(source, activity)
    reads = dict(r2.RECEIPT_READS) if r2 else {}
    if sum(reads.values()) >= RECEIPTS_REPORTED:  # Landing receipts read once per process (#3133)
        from ingestion.common.report import annotate

        annotate("notice", f"{source} {activity} receipt reads", reads)


def _annotate_crash(source: str, activity: str, error: BaseException) -> None:
    """Publish an activity crash as an error annotation (#843): job logs are not readable by AI sessions."""
    from ingestion.common.report import annotate

    frames = traceback.extract_tb(error.__traceback__)
    where = [f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno} {f.name}" for f in frames[-3:]]
    detail = error.code if isinstance(error, SystemExit) else str(error)
    annotate(
        "error", f"{source} {activity} crashed", {"error": type(error).__name__, "message": detail, "where": where}
    )


if __name__ == "__main__":
    sys.exit(main())
