"""The list of all measures as one light file for the explorer and the programs (EXPL-001, EXPL-018)."""

from __future__ import annotations

from datetime import UTC, date, datetime
import gzip
import hashlib
import json
from pathlib import Path
import re
from typing import Any

import yaml

from ingestion.common import r2
from ops.access import terms_for
from warehouse.kpi_rules import adding_up

FILE = "06_published/portal/v1/measures.json"
LIMIT = 1_000_000
GOLD_SHAPE_PATH = Path(__file__).resolve().parents[2] / "ops" / "gold_shape.yaml"
FREQUENCY_ORDER = ("H", "D", "W", "M", "Q", "S", "A")
AREA_LEVELS = (("country", "country"), ("wojewodztwo", "voivodeship"), ("powiat", "county"), ("gmina", "commune"))
PLAIN_KEY = re.compile(r"[A-Za-z0-9_.:-]+")


def _text(value: Any) -> str:
    """The text of a value, empty when it is not a text."""
    return value if isinstance(value, str) else ""


def _rows(connection: Any, name: str) -> list[dict[str, Any]]:
    """All rows of one table of the catalogue."""
    return connection.load_table(name).scan().to_arrow().to_pylist()


def _by_key(rows: list[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    """The rows by one of their keys."""
    return {str(row[key]): row for row in rows if row.get(key)}


def _details(row: dict[str, Any]) -> dict[str, Any]:
    """The details of a catalogue row as a dict, empty when they are not one."""
    data = json.loads(_text(row.get("details")) or "{}")
    return data if isinstance(data, dict) else {}


def _year(value: Any) -> int | None:
    """The year of a date, None when there is no date."""
    return value.year if isinstance(value, date) else None


def _sentence(text: str) -> str:
    """The reason with a capital letter and a full stop; an empty text stays empty."""
    if not text:
        return ""
    sentence = text[:1].upper() + text[1:]
    return sentence if sentence.endswith(".") else sentence + "."


def _block(key: str) -> str:
    """The name of the file of the details: the key itself when it is plain, else a short hash of it."""
    if PLAIN_KEY.fullmatch(key):
        return key
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _frequency(text: str) -> str:
    """The finest frequency letter of a text such as "|A|M|", empty when there is none."""
    letters = {part for part in text.split("|") if part}
    return next((letter for letter in FREQUENCY_ORDER if letter in letters), "")


def _frequency_words() -> dict[str, str]:
    """The word of each frequency letter, such as "annual" for A, as ops/gold_shape.yaml gives them."""
    shape = yaml.safe_load(GOLD_SHAPE_PATH.read_text(encoding="utf-8"))
    return {str(letter): str(word) for letter, word in shape["subject_fact_frequencies"].items()}


def _table(subject: str, letter: str, words: dict[str, str]) -> str:
    """The fact table of a subject at one frequency, empty when there is none."""
    word = words.get(letter, "")
    return f"gold.fact_{subject}_{word}" if subject and word else ""


def _areas_by_measure(rows: list[dict[str, Any]]) -> dict[str, list[str]]:
    """The area levels of each measure, in the order of AREA_LEVELS."""
    members: dict[str, set[str]] = {}
    for row in rows:
        if row.get("dimension") == "geography":
            members.setdefault(_text(row.get("measure_key")), set()).update(row.get("members") or [])
    return {key: [label for word, label in AREA_LEVELS if word in found] for key, found in members.items()}


def _checked(catalogue: dict[str, dict[str, Any]], source: str) -> str:
    """The newest day of the data of a source, empty when it is not known."""
    fresh = _details(catalogue.get(f"source:{source}", {})).get("freshness")
    newest = fresh.get("newest") if isinstance(fresh, dict) else None
    return newest if isinstance(newest, str) else ""


def _measure_line(
    row: dict[str, Any], catalogue: dict[str, dict[str, Any]], areas: list[str], words: dict[str, str]
) -> dict[str, Any]:
    """The line of one measure of Gold, its texts from the catalogue."""
    key = _text(row.get("measure_key"))
    source = _text(row.get("source_system"))
    entry = catalogue.get(f"measure:{key}", {})
    publisher = _text(entry.get("publisher"))
    unit = _text(entry.get("unit"))
    can_sum, _, reason = adding_up.rule(source, key, _text(row.get("unit_key")))
    letter = _frequency(_text(row.get("frequencies")))
    return {
        "id": key,
        "kpi": False,
        "name_en": _text(entry.get("name_en")),
        "name_pl": _text(entry.get("name_pl")),
        "unit": unit,
        "publisher": publisher,
        "subject": _text(entry.get("subject")).split(".")[0],
        "frequency": letter,
        "areas": areas,
        "firstYear": _year(row.get("first_date")),
        "lastYear": _year(row.get("last_date")),
        "ways": ["sum"] if can_sum else [],
        "reason": _sentence(_text(reason)),
        "public": terms_for.terms_for(source, _text(row.get("block_id"))) is not None,
        "table": _table(_text(row.get("subject_area")), letter, words),
        "keys": {key: {"publisher": publisher, "unit": unit, "checked": _checked(catalogue, source)}},
        "block": _block(key),
    }


def _bridged(rows: list[dict[str, Any]]) -> dict[str, list[str]]:
    """The measure keys of each KPI, in the order of gold.bridge_kpi_measure."""
    found: dict[str, list[str]] = {}
    for row in rows:
        found.setdefault(_text(row.get("kpi_key")), []).append(_text(row.get("measure_key")))
    return found


def _kpi_line(
    row: dict[str, Any], keys: list[str], lines: dict[str, dict[str, Any]], source_of: dict[str, str]
) -> dict[str, Any]:
    """The line of a published KPI: its first measure, of the first source of the KPI, sets frequency and more."""
    sources = _details(row).get("sources")
    names = sources if isinstance(sources, list) else []
    ordered = sorted(keys, key=lambda key: names.index(source_of[key]) if source_of[key] in names else len(names))
    parts = [lines[key] for key in ordered]
    first = parts[0]
    name = _text(row.get("name"))
    return {
        "id": name,
        "kpi": True,
        "name_en": _text(row.get("name_en")),
        "name_pl": _text(row.get("name_pl")),
        "unit": _text(row.get("unit")),
        "publisher": _text(row.get("publisher")),
        "subject": _text(row.get("subject")).split(".")[0],
        "frequency": first["frequency"],
        "areas": [label for _, label in AREA_LEVELS if any(label in part["areas"] for part in parts)],
        "firstYear": min(part["firstYear"] for part in parts),
        "lastYear": max(part["lastYear"] for part in parts),
        "ways": first["ways"],
        "reason": first["reason"],
        "public": all(part["public"] for part in parts),
        "table": first["table"],
        "keys": {key: lines[key]["keys"][key] for key in ordered},
        "block": _block(name),
    }


def _kpi_lines(
    catalogue: dict[str, dict[str, Any]],
    bridged: dict[str, list[str]],
    lines: dict[str, dict[str, Any]],
    source_of: dict[str, str],
) -> list[dict[str, Any]]:
    """The lines of the published KPIs that have a measure in Gold."""
    found: list[dict[str, Any]] = []
    for row in catalogue.values():
        if row.get("kind") != "kpi" or _details(row).get("status") != "published":
            continue
        keys = [key for key in bridged.get(_text(row.get("name")), []) if key in lines]
        if keys:
            found.append(_kpi_line(row, keys, lines, source_of))
    return found


def measures(connection: Any) -> list[dict[str, Any]]:
    """One line per published KPI and per measure of Gold, KPIs first, then by name."""
    catalogue = _by_key(_rows(connection, "meta.catalogue_entry"), "key")
    areas = _areas_by_measure(_rows(connection, "gold.measure_dimensions"))
    words = _frequency_words()
    indicators = [row for row in _rows(connection, "gold.dim_indicator") if not row["is_special"]]
    lines = {
        _text(row.get("measure_key")): _measure_line(
            row, catalogue, areas.get(_text(row.get("measure_key")), []), words
        )
        for row in indicators
    }
    source_of = {_text(row.get("measure_key")): _text(row.get("source_system")) for row in indicators}
    bridged = _bridged(_rows(connection, "gold.bridge_kpi_measure"))
    rows = [*_kpi_lines(catalogue, bridged, lines, source_of), *lines.values()]
    return sorted(rows, key=lambda line: (not line["kpi"], line["name_en"] or line["name_pl"], line["id"]))


def content(lines: list[dict[str, Any]], made: str, everyone: bool = False) -> dict[str, Any]:
    """The file: the lines and the time made; for everyone only the lines that are public."""
    shown = [line for line in lines if line["public"] or not everyone]
    return {"made": made, "measures": shown}


def main(now: str = "", everyone: bool = False) -> int:
    """The step explorer.measures_file: writes FILE; prints an error and writes nothing when it is too large."""
    stamp = now or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = json.dumps(
        content(measures(r2.catalog()), stamp, everyone), separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    packed = gzip.compress(body)
    if len(packed) >= LIMIT:
        print(f"::error::measures: {len(packed) / 1_000_000:.1f} MB, not written")
        return 1
    r2.storage_client().put_object(
        Bucket=r2.req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Key=FILE, Body=body, ContentType="application/json"
    )
    return 0
