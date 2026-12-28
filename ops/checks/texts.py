"""Rules about the shape of Gold and the texts of the models.

Moved here from ops/repo_check.py by DOCS-002.
Holds, unchanged: GOLD_SHAPE, GOLD_MODELS, FREQUENCY_FACT, NOT_ENTITY, NOT_ENTITY_FOLDERS, BREAKDOWN_JSON,
BREAKDOWN_JSON_ALIAS, BREAKDOWN_JSON_TOKEN, SQL_COMMENT, ENTITY_SQL, SUBJECT_AREAS, FACT_MODEL, FACT_PARTS,
FACT_PART_REASONS, FACT_TYPES, breakdown_json_alias, breakdown_json_reader, breakdown_json_tables, fact_name,
subject_fact_problem, read_csv, fact_part_problems, BRIDGE, table_type, per_block_names, gold_shape_violations,
base_gold_shape, FACT_FREQUENCIES, fact_frequency_lists, gold_shape, CONFIG_LINE, model_headers, module_docstrings.
"""

from __future__ import annotations

import ast
import csv
import os
from pathlib import Path
import re
import sys

import yaml

from ops.checks.gold import GOLD_ALIAS, git

ROOT = Path(__file__).resolve().parents[2]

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


SCHEMA_SQL = re.compile(r"config\([^)]*\bschema\s*=\s*['\"]([^'\"]+)['\"]")


def own_schemas(files: list[Path]) -> dict[str, str]:
    """The schema that a Gold model or a seed names in its own settings, by name: config(schema=...) in its SQL, else
    `config: {schema: ...}` in its properties file (the SQL wins, as in dbt); a name that names none is left out."""
    named: dict[str, str] = {}
    for f in files:
        if (
            f.suffix == ".yml"
            and (ROOT / f).exists()
            and (f.parent.is_relative_to(GOLD_MODELS) or f.parent == Path("warehouse/seeds"))
        ):
            data = yaml.safe_load((ROOT / f).read_text(encoding="utf-8")) or {}
            for entry in [*(data.get("models") or []), *(data.get("seeds") or [])]:
                schema = (entry.get("config") or {}).get("schema")
                if schema:
                    named[entry["name"]] = str(schema)
    for f in files:
        if f.suffix == ".sql" and f.parent.is_relative_to(GOLD_MODELS) and (ROOT / f).exists():
            found = SCHEMA_SQL.search((ROOT / f).read_text(encoding="utf-8"))
            if found:
                named[f.stem] = found.group(1)
    return named


CONFIG_TABLE_TYPE = re.compile(r"config\([^)]*\btable_type['\"]?\s*:\s*['\"]([a-z_]+)['\"]")


def sql_table_type(path: Path) -> str | None:
    """The table type that the SQL names in its config(meta=...), comments removed, or None."""
    if not (ROOT / path).exists():
        return None
    found = CONFIG_TABLE_TYPE.search(SQL_COMMENT.sub(" ", (ROOT / path).read_text(encoding="utf-8")))
    return found.group(1) if found else None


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
    # a model or seed whose own settings name another schema than gold is not judged here (DOCS-017)
    elsewhere = {name for name, schema in own_schemas(files).items() if schema != "gold"}
    models = {
        f.stem: f
        for f in files
        if f.suffix in (".sql", ".py") and f.parent.is_relative_to(GOLD_MODELS) and f.stem not in elsewhere
    }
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
        "seeds": {
            f.stem
            for f in files
            if f.parent.is_relative_to(Path("warehouse/seeds")) and f.suffix == ".csv" and f.stem not in elsewhere
        },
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
        kind = table_type(alias or name, conformed, sources)
        said = metas.get(name, {}).get("table_type") or sql_table_type(f)
        if kind is None and said == "report":  # counts about the tables, beside the four types (DIM-008)
            continue
        entity = not NOT_ENTITY.search(name) and not NOT_ENTITY_FOLDERS & set(f.parts)
        if entity and not any(official.fullmatch(column) for column in columns.get(name, ())):
            found["entity_tables_without_identifier"].add(name)
        # D55: the table (alias, else file name) is of one type, and the table name drops the retired prefix poc_
        judged = alias or name
        if kind is None or judged.startswith("poc_"):
            found["untyped"].add(name)
            details[name] = f"the table is gold.{judged}"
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
                or table in models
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
