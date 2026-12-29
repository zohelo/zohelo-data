"""Rules about the lists kept as CSV and the form of the SQL files.

Moved here from ops/repo_check.py by DOCS-002.
Holds, unchanged: SQLFLUFF, SQLFLUFF_ALL, changed_paths, macro_users, sqlfluff_targets, sqlfluff, tool, SEED_KEYS,
SEED_ROW_OWNER, SEED_ROWS_OPTIONAL, SEED_ROWS_SHARED, seed_file_problems, seed_rows_problems, SEED_ROW_READERS,
seed_files, seed_properties_problems.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path
import re
import subprocess
import sys

import yaml

from ops.checks.gold import MACRO_NAME, git

ROOT = Path(__file__).resolve().parents[2]

SQLFLUFF = "sqlfluff==4.4.0"  # pinned here so the workflow does not change when the version does

# A change to any of these can change how every model lints, so it lints all of them.
SQLFLUFF_ALL = ("pyproject.toml", ".sqlfluff", ".sqlfluffignore")
OWN_FILE = "ops/checks/lists.py"  # holds the pinned version; when it changes, every model is looked at again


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
    if f'SQLFLUFF = "{SQLFLUFF}"' not in git("show", f"{merge_base}:{OWN_FILE}").stdout:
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


# A file of a list kept as rows may be named after a subject (DOCS-017): subject_<name>.csv.
SUBJECT_FILE = re.compile(r"subject_[a-z0-9]+(_[a-z0-9]+)*")


def owner_problems(name: str, stem: str, table: list[list[str]], sources: set[str]) -> list[str]:
    """What the rows of one file of a list kept per source get wrong in their owner column (SEED_ROW_OWNER); pure.
    A subject file (subject_<name>.csv) may hold rows of any declared source; a source's file only its own rows."""
    from warehouse import seed_rows

    owner = SEED_ROW_OWNER.get(name)
    if owner not in table[0] or stem == seed_rows.SHARED:
        return []
    at = table[0].index(owner)
    where = f"warehouse/seed_rows/{name}/{stem}.csv"
    if SUBJECT_FILE.fullmatch(stem):
        return [
            f"{where} row {number}: {owner} {row[at]} is not a declared source"
            for number, row in enumerate(table[1:], start=2)
            if row[at] not in sources
        ]
    return [
        f"{where} row {number}: {owner} {row[at]} belongs in warehouse/seed_rows/{name}/{row[at]}.csv"
        for number, row in enumerate(table[1:], start=2)
        if row[at] != stem
    ]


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
    declared source or a subject (subject_<name>.csv); ``_shared.csv`` has no more rows than at the split
    (SEED_ROWS_SHARED); in a source's file the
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
        if stem != seed_rows.SHARED and stem not in sources and not SUBJECT_FILE.fullmatch(stem):
            problems.append(
                f"{where}: the file is named after the source that adds the rows "
                f"(ingestion/sources/<source_system>.yaml) or a subject (subject_<name>.csv); {stem} is neither"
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
        problems += owner_problems(name, stem, table, sources)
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
