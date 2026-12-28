"""Which models the scheduled build must rebuild: only those whose inputs or code changed.

Owner policy #822: scheduled runs are incremental only. The daily build used to rewrite
every model in full (silver.bdl_observations alone ~229 M rows) although most Bronze
inputs change weekly at most. This plan is stateless: it reads Iceberg metadata only
(no data scan) and dbt's manifest from `dbt parse`.

After a successful build every model it built carries two table properties:
``zohelo.built_from_ms`` (when that build started) and ``zohelo.build_fingerprint``
(its SQL and config, the project's macros/dimensions/settings and requirements). The per-source
macro files (``macros/sources/``, docs/source-registration.md) count only for the models that use
them, so a new source's file rebuilds the Gold models that read it and what is built on them, not
every model of every source. A model is rebuilt when

- its table is missing or has no properties (never built by this rule, or the last build failed),
- its fingerprint differs (the code changed),
- an upstream model is rebuilt in this run, or
- an input changed after its build started: a Bronze source's current snapshot, or an
  upstream table's ``built_from_ms`` (its snapshot time if it has none, e.g. the
  Eurostat and BDL observations, written per entity by their loaders, #875).

An incremental model (materialized='incremental') is rebuilt
incrementally, except when its own code changed, it has no build properties or no table: then it is
listed in ``full_refresh`` and the build passes it as the dbt var ``full_refresh_models``
(the model's config turns that into a full refresh of that model only).

Per-block incremental models (#3204 PR B, D39; incremental_strategy ``gold_blocks``, macros/poc_incremental.sql):
poc_dim_series and poc_dim_breakdown, _slot, _member (the five frequency facts until P4 PR 7, #3665) replace only the
Gold blocks listed in ``changed_blocks`` (the blocks rebuilt in this run, and those changed after the model's last
build) and delete the rows of blocks no longer registered. Their fingerprint leaves out the block list and the
per-source macro files (the "core"), so a new source is a block change, not "code changed"; the block list they were
built with is the property ``zohelo.build_blocks``, and a different list ("blocks changed") rebuilds them
incrementally. Once more than half of an incremental table's counted rows (per-block or not, e.g. the Silver models of
strategy ``silver_units``, D44) are position deletes ("position deletes"), it is rebuilt in full. Compaction is off
(#875), so every replacement adds a data file and delete files, and a small block replaced every run never reaches that
share: the live data and delete files after their last full build are the property ``zohelo.base_files``, and once more
than FILE_GROWTH_LIMIT files were added since ("file growth"), the table is rebuilt in full too. A failed run or test
does not clear the properties of an incremental table (it is the same table, unlike a swapped one): the next plan sees
"input changed" for the blocks newer than its last recorded build and replaces each of them again (``since``).

A model whose source table does not exist yet (a new source before its first Bronze load), directly or
through other models, is left out and listed under ``waiting``. A Gold block (a model tagged ``gold_block``,
listed by ``poc_block_models()``, macros/source_registration.sql) stops that: it waits itself, but the models that
union the blocks (the dimensions and checks) are planned as usual and read only the blocks whose table
exists (``poc_observations()``), so a new source's block contributes zero rows until its first run instead
of holding back the whole Gold layer. Those blocks are listed again under ``empty_blocks``, but only when
their own table does not exist either. A model also does not wait for a parent it declares optional (config
meta ``optional_parents``, read through ``poc_optional_ref()``: the Silver tables the shared geography map reads
only for a source's own codes), so one source without Bronze cannot hold back the map and every block that
reads it (#2903).

A source table that exists without a snapshot (created, never written: a source whose first read failed after
the loader created the table) counts as not existing (``never_written``), and so does a waiting model's own table
without a snapshot: it holds no rows that could go stale, so the model waits instead of stalling the build.

A waiting model that already has a table is not a new source: an input it was built from is gone, or a new
input was added to it before that input's first load. It is listed under ``stalled`` with the missing source
tables, and the build stops before dbt runs (warehouse/build.py): such a model would otherwise stay frozen
without a word, and a stalled Gold block must never be passed on as an empty one.

Table compaction also makes a new snapshot, so a compacted input causes a rebuild:
conservative, never a missed change.

A model materialized ``gold_external`` (a subject fact, Gold redesign P4 #3665: written per block by
warehouse/observations.py and warehouse/facts.py, never by dbt) is never selected and never recorded; its table's
snapshot is what its children compare with their own build ("input changed").
"""

from __future__ import annotations

from collections.abc import Iterable
import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Any

from warehouse import seed_rows
from warehouse.build_parts.changed_inputs import SOURCE_MACROS, VALUE_RANGES, code_text, relation, source_macro_files
from warehouse.build_parts.changed_inputs import SQL_CODE_DIFFER as SQL_CODE_DIFFER
from warehouse.build_parts.changed_inputs import SQL_CODE_NONE as SQL_CODE_NONE
from warehouse.build_parts.changed_inputs import SQL_CODE_SAME as SQL_CODE_SAME
from warehouse.build_parts.changed_inputs import sql_code as sql_code
from warehouse.build_parts.changed_rules import (
    BASE_FILES,
    BLOCK_TAG,
    BUILD_BLOCKS,
    BUILT_FROM,
    FINGERPRINT,
    OBSERVATIONS_MACRO,
    START_MARGIN_MS,
    block_set,
    file_growth,
    live_files,
    never_written,
    table_state,
    too_many_deletes,
    waiting_tests,
)

PROJECT = Path(__file__).resolve().parent

OPTIONAL_PARENTS = "optional_parents"  # config meta: parents (model names) a model reads only when they exist

# Code outside a model's own SQL that can change what it writes.
SHARED_CODE = ("macros", "dbt_project.yml", "../requirements.txt")

DOC_SUFFIXES = (".md",)  # documentation among the shared code: in no fingerprint

# A model that reads a code list kept per source (config meta of warehouse/seed_rows.py) is fingerprinted with the
# list's files, as a seed is with its CSV: dbt's checksum of the model covers its SQL only.
SEED_ROWS = seed_rows.META

# Models dbt never writes (Gold redesign P4, #3665 choice 8): materialized gold_external (macros/materializations/), the
# subject facts that warehouse/observations.py and warehouse/facts.py write per block. Never selected and never
# recorded; a model that reads one is rebuilt when the table's snapshot is newer than its own build (input changed).
EXTERNAL = "gold_external"

# Rebuild reasons after which an incremental model's rows cannot be trusted to follow its code, or (position deletes)
# its table should be rewritten.
FULL_REFRESH_REASONS = ("no build properties", "code changed", "table missing", "position deletes", "file growth")

# Per-block incremental models (#3204 PR B, D39, macros/poc_incremental.sql): poc_dim_series and the breakdown
# dimensions replace only the Gold blocks the plan lists in ``changed_blocks``.
BLOCK_STRATEGY = "gold_blocks"  # their incremental_strategy


def dbt_env() -> dict[str, str]:
    """The environment of a dbt command. dbt runs in warehouse/, where a relative PYTHONPATH (the workflows set ".")
    no longer reaches the repository, and the DuckDB log plugin imports `ingestion` and `warehouse`."""
    return {**os.environ, "PYTHONPATH": str(PROJECT.parent)}


def manifest(target: str = "prod") -> dict[str, Any]:
    """dbt's manifest of the project, freshly parsed (no database access)."""
    command = [
        "dbt",
        "parse",
        "--target",
        target,
        "--project-dir",
        str(PROJECT),
        "--profiles-dir",
        str(PROJECT),
        "--no-partial-parse",
    ]
    completed = subprocess.run(command, cwd=PROJECT, env=dbt_env(), text=True, capture_output=True)
    if completed.returncode != 0:
        raise RuntimeError(f"dbt parse failed: {completed.stdout[-1500:]} {completed.stderr[-500:]}")
    return json.loads((PROJECT / "target" / "manifest.json").read_text())


def shared_digest(project: Path = PROJECT) -> str:
    """One digest of the code every model shares; the files under SOURCE_MACROS and VALUE_RANGES are not in it.
    Each file enters as code_text(): an edit of comments or layout alone changes no fingerprint, so it rebuilds
    nothing (before 27 November any byte did, and a comment fix rebuilt every model). ``project``: another copy of
    warehouse/ (ops/repo_check.py compares with the merge base)."""
    digest = hashlib.sha256()
    apart = {(project / SOURCE_MACROS).resolve(), (project / VALUE_RANGES).resolve()}
    for name in SHARED_CODE:
        root = (project / name).resolve()
        for path in sorted(root.rglob("*") if root.is_dir() else [root]):
            if path.is_file() and not apart & set(path.parents) and path.suffix not in DOC_SUFFIXES:
                digest.update(str(path.relative_to(root.parent)).encode() + b"\0" + code_text(path) + b"\0")
    return digest.hexdigest()


def files_digest(files: list[str]) -> str:
    """Digest of project files by path and content; "" for none."""
    if not files:
        return ""
    digest = hashlib.sha256()
    for name in files:
        digest.update(name.encode() + b"\0" + (PROJECT / name).read_bytes() + b"\0")
    return digest.hexdigest()


def list_files(node: dict[str, Any]) -> list[str]:
    """The file with a list that a model names in its settings (`list_file`, macros/rules/operations/list_file.sql)."""
    name = node.get("config", {}).get("list_file")
    if name and not (PROJECT / name).is_file():
        raise RuntimeError(f"no file {Path(name).name}")
    return [name] if name else []


def models(meta: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """unique_id → name, namespace, table, parents (unique ids of models, seeds and sources), fingerprint.
    Seeds are planned like models: their checksum is the CSV's, so an edited seed rebuilds itself
    and the models that ref it. A model that reads a code list kept per source (config meta SEED_ROWS) has the
    list's files in its fingerprint, so an added or edited file does the same."""
    shared = shared_digest()
    per_source = source_macro_files(meta)
    nodes = {**meta["nodes"], **meta["sources"]}
    blocks = {
        uid
        for uid, node in meta["nodes"].items()
        if node.get("resource_type") == "model" and BLOCK_TAG in node.get("tags", [])
    }
    out = {}
    for uid, node in meta["nodes"].items():
        if node.get("resource_type") not in ("model", "seed"):
            continue
        # Parents' resolved relations: repointing a source or ref to another table is a change.
        upstream = node.get("depends_on", {}).get("nodes", [])  # a seed lists none
        parents = sorted(".".join(relation(nodes[p])) for p in upstream if p in nodes)
        listed = node.get("config", {}).get("meta", {}).get(SEED_ROWS)
        rows = [path.relative_to(PROJECT).as_posix() for path in seed_rows.files(listed)] if listed else []
        rows += list_files(node)
        code = json.dumps(
            [
                shared,
                node["checksum"]["checksum"],
                node.get("config", {}),
                parents,
                files_digest(per_source[uid] + rows),
            ],
            sort_keys=True,
            default=str,
        )
        # A per-block model: the code without the per-source macro files and the block parents (#3204 PR B).
        core = json.dumps(
            [
                shared,
                node["checksum"]["checksum"],
                node.get("config", {}),
                sorted(".".join(relation(nodes[p])) for p in upstream if p in nodes and p not in blocks),
                files_digest(rows),
            ],
            sort_keys=True,
            default=str,
        )
        config = node.get("config", {})
        incremental = config.get("materialized") == "incremental"
        per_block = incremental and config.get("incremental_strategy") == BLOCK_STRATEGY
        external = config.get("materialized") == EXTERNAL
        out[uid] = {
            "name": node["name"],
            "namespace": relation(node)[0],
            "table": relation(node)[1],
            "parents": [p for p in upstream if p.startswith(("model.", "source.", "seed."))],
            # A per-block model's code is its core: a block added or removed is not "code changed" (a full refresh)
            # but a block change, replaced incrementally (block_set()).
            "fingerprint": hashlib.sha256((core if per_block else code).encode()).hexdigest()[:32],
            "incremental": incremental,
            "per_block": per_block,
            "external": external,
            "block": uid in blocks,
            "optional": set(node.get("config", {}).get("meta", {}).get(OPTIONAL_PARENTS) or []),
        }
    return out


def plan(cat, meta: dict[str, Any]) -> dict[str, Any]:
    """{"select": model names to build, "reasons": name → why, "unchanged": count,
    "full_refresh": incremental models among them to rebuild in full, "changed_blocks": the Gold blocks the
    per-block incremental models replace (the dbt var changed_blocks), "waiting": models left out because a
    source table they read does not exist yet, "empty_blocks": the Gold blocks among them that have no table
    either, read as zero rows, "stalled": waiting model → the missing source tables, for every waiting model
    that has a table (the build must stop on any), "waiting_tests": the data tests that read a waiting model
    (waiting_tests; the build leaves them out)}."""
    graph = models(meta)
    relations = {uid: (m["namespace"], m["table"]) for uid, m in graph.items()}
    for uid in {p for m in graph.values() for p in m["parents"] if p.startswith("source.")}:
        relations[uid] = relation(meta["sources"][uid])
    state = {uid: table_state(cat, *rel) for uid, rel in relations.items()}

    def updated(uid: str) -> int:
        s = state[uid]
        if s is None:
            return 0  # a missing source cannot have changed since; dbt will fail on it if read
        return s["built_from_ms"] if s["built_from_ms"] is not None else s["snapshot_ms"]

    blocked: dict[str, bool] = {}

    def waiting(uid: str) -> bool:
        """True when a source table this model reads (directly or through other models) does not exist yet:
        a newly onboarded source whose first Bronze load has not run. Building it would fail every pipeline's
        build, so it waits and is listed under "waiting". A waiting Gold block does not make its children
        wait: they skip a block whose table does not exist (poc_observations). Nor does a parent the model
        declares optional (poc_optional_ref)."""
        if uid not in blocked:
            blocked[uid] = bool(missing_sources(uid))
        return blocked[uid]

    missing: dict[str, set[str]] = {}

    def missing_sources(uid: str) -> set[str]:
        """The source tables that do not exist and make this model wait (through other models too)."""
        if uid not in missing:
            model = graph[uid]
            found = {p for p in model["parents"] if p.startswith("source.") and never_written(state.get(p))}
            for p in model["parents"]:
                if p in graph and not graph[p]["block"] and graph[p]["name"] not in model["optional"]:
                    found |= missing_sources(p)
            missing[uid] = found
        return missing[uid]

    def rebuild() -> dict[str, str]:
        """name → why, for every model to rebuild."""
        reasons: dict[str, str] = {}
        done: dict[str, bool] = {}

        def stale(uid: str) -> bool:
            if uid in done:
                return done[uid]
            model, own = graph[uid], state[uid]
            if waiting(uid):
                done[uid] = False
                return False
            upstream = [p for p in model["parents"] if p in graph and stale(p)]
            reason = None
            if model["external"]:
                reason = None
            elif own is None:
                reason = "table missing"
            elif own["built_from_ms"] is None or own["fingerprint"] is None:
                reason = "no build properties"
            elif own["fingerprint"] != model["fingerprint"]:
                reason = "code changed"
            elif model["incremental"] and too_many_deletes(own):
                reason = "position deletes"
            elif model["incremental"] and file_growth(own):
                reason = "file growth"
            elif upstream:
                reason = "upstream rebuilt: " + ", ".join(graph[p]["name"] for p in upstream[:3])
            else:
                newer = [p for p in model["parents"] if updated(p) > own["built_from_ms"]]
                if newer:
                    reason = "input changed: " + ", ".join(".".join(relations[p]) for p in newer[:3])
                elif model["per_block"] and own.get("build_blocks") != blocks_now:
                    reason = "blocks changed"  # a block removed (an added one is rebuilt itself: upstream rebuilt)
            if reason:
                reasons[model["name"]] = reason
            done[uid] = reason is not None
            return done[uid]

        for uid in graph:
            stale(uid)
        return reasons

    blocks_now = block_set(meta)
    reasons = rebuild()
    waits = sorted(graph[u]["name"] for u, b in blocked.items() if b)
    full = sorted(
        m["name"]
        for m in graph.values()
        if m["incremental"] and reasons.get(m["name"], "").partition(":")[0] in FULL_REFRESH_REASONS
    )
    # The blocks the per-block models replace: each block rebuilt in this run, and each block whose table changed
    # after the last build of a per-block model rebuilt incrementally (its rows there may be older). Replacing a
    # block that did not change rewrites the same rows, so one list serves every such model.
    incremental_now = [u for u, m in graph.items() if m["per_block"] and m["name"] in reasons and m["name"] not in full]
    since = min((state[u]["built_from_ms"] for u in incremental_now), default=None)
    changed_blocks = sorted(
        m["name"]
        for u, m in graph.items()
        if m["block"]
        and not blocked.get(u)
        and (m["name"] in reasons or (since is not None and state[u] is not None and updated(u) > since))
    )
    return {
        "select": sorted(reasons),
        "reasons": reasons,
        "unchanged": len(graph) - len(reasons) - sum(blocked.values()),
        "full_refresh": full,
        "changed_blocks": changed_blocks,
        "waiting": waits,
        "waiting_tests": sorted(waiting_tests(meta, waits).values()),
        "empty_blocks": sorted(
            graph[u]["name"] for u, b in blocked.items() if b and graph[u]["block"] and state[u] is None
        ),
        "stalled": {
            graph[u]["name"]: sorted(".".join(relations[p]) for p in missing[u])
            for u, b in sorted(blocked.items(), key=lambda item: graph[item[0]]["name"])
            if b and not never_written(state[u])
        },
    }


def _case_meta(models: dict[str, bool], tests: dict[str, tuple[list[str], bool, str]]) -> dict[str, Any]:
    """A minimal manifest for WAITING_TESTS_CASES: model name → is a Gold block; test name → (the models it
    depends on, whether it calls poc_observations(), its raw code)."""
    nodes: dict[str, Any] = {
        f"model.p.{name}": {"resource_type": "model", "name": name, "tags": [BLOCK_TAG] if block else []}
        for name, block in models.items()
    }
    for name, (parents, observations, code) in tests.items():
        nodes[f"test.p.{name}"] = {
            "resource_type": "test",
            "name": name,
            "raw_code": code,
            "depends_on": {
                "nodes": [f"model.p.{p}" for p in parents],
                "macros": [f"macro.p.{OBSERVATIONS_MACRO}"] if observations else [],
            },
        }
    return {"nodes": nodes}


_CASE = _case_meta(
    {"poc_build_a": True, "poc_build_b": True, "silver_new": False, "poc_dim_series": False},
    {
        # every block through poc_observations(), and a shared dimension: runs while a block waits
        "fact_grain": (["poc_build_a", "poc_build_b", "poc_dim_series"], True, "from ({{ poc_observations() }})"),
        # a block read directly (a column test of the block, a singular test that refs it): held back
        "not_null_poc_build_b_value": (["poc_build_b"], False, "{{ test_not_null(**_dbt_generic_test_kwargs) }}"),
        "b_complete": (["poc_build_b", "poc_build_a"], True, "{{ poc_observations() }} join {{ ref('poc_build_b') }}"),
        # a waiting model that is not a Gold block: held back even through poc_observations()
        "mixed": (
            ["poc_build_a", "poc_build_b", "silver_new"],
            True,
            "{{ poc_observations() }} {{ ref('silver_new') }}",
        ),
        "silver_only": (["silver_new"], False, "select * from {{ ref('silver_new') }}"),
        "dims": (["poc_dim_series"], False, "select * from {{ ref('poc_dim_series') }}"),
    },
)

# waiting_tests() cases that ops/repo_check.py asserts (`configuration`, waiting_tests_cases): (manifest, waiting
# model names, the test names held back).
WAITING_TESTS_CASES = [
    (_CASE, [], []),
    (_CASE, ["poc_build_b"], ["b_complete", "not_null_poc_build_b_value"]),
    (_CASE, ["poc_build_a"], []),
    (_CASE, ["silver_new"], ["mixed", "silver_only"]),
    (_CASE, ["poc_build_b", "silver_new"], ["b_complete", "mixed", "not_null_poc_build_b_value", "silver_only"]),
    (_CASE, ["poc_dim_series"], ["dims", "fact_grain"]),
]


TEST_OK = ("pass", "warn")  # dbt test statuses that leave a model trusted


def record(
    cat,
    meta: dict[str, Any],
    results: Iterable[dict[str, Any]],
    started_ms: int,
    full_refresh: Iterable[str] = (),
) -> dict[str, Any]:
    """Set the build properties on each model the build wrote whose own tests all passed (dbt
    run results). A table model with a failing test, or whose property write fails, keeps no
    properties (the build swapped in a new table) and is rebuilt (and tested) next time; write failures are reported,
    not raised. An incremental table keeps its old properties instead, so the next plan finds its inputs newer than
    its last recorded build ("input changed") and, for a per-block model, replaces those blocks again.
    ``full_refresh``: the plan's full refreshes; an incremental model among them (or one without the property yet)
    records its live files as BASE_FILES, the baseline of "file growth".
    A `warn` result is a pass at the severity the project declared (e.g. bdl_observations.year
    not_null warns on every build), so only `fail`, `error`, `skipped` and unknown statuses
    make a model untrusted."""
    results = list(results)
    full_refresh = set(full_refresh)
    graph = {m["name"]: m for m in models(meta).values()}
    blocks_now = block_set(meta)
    failed_tests = {
        r["unique_id"] for r in results if r["unique_id"].startswith("test.") and r["status"] not in TEST_OK
    }
    untrusted = {
        p.split(".")[-1] for t in failed_tests for p in meta["nodes"].get(t, {}).get("depends_on", {}).get("nodes", [])
    }
    built = [
        r["unique_id"].split(".")[-1]
        for r in results
        if r["unique_id"].startswith(("model.", "seed.")) and r["status"] == "success"
    ]
    recorded, failed = 0, []
    for name in built:
        model = graph.get(name)
        if model is None or model["external"] or name in untrusted:
            continue
        try:
            table = cat.load_table((model["namespace"], model["table"]))
            props = {BUILT_FROM: str(started_ms - START_MARGIN_MS), FINGERPRINT: model["fingerprint"]}
            if model["per_block"]:
                props[BUILD_BLOCKS] = blocks_now
            if model["incremental"]:
                snapshot = table.current_snapshot()
                files = live_files(snapshot.summary if snapshot else None)
                if files is not None and (name in full_refresh or BASE_FILES not in table.properties):
                    props[BASE_FILES] = str(files)
            with table.transaction() as tx:
                tx.set_properties(props)
            recorded += 1
        except Exception as exc:  # any failure only means a rebuild next run
            failed.append(f"{name}: {type(exc).__name__}: {str(exc)[:200]}")
    return {"recorded": recorded, "failed": failed[:5]}
