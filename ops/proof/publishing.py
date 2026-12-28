"""The whole publishing run on a small sample, in memory: `run.py activity --source platform --activity gold.publish`.

    from ops.proof.publishing import Publishing, value

    with Publishing([value("unemployment_rate", "eurostat:UNE_RT_A:PC_ACT", "PL", "2025", 3.1)]) as run:
        run.start()
        run.json("06_published/v1/status.json")
        run.keys("06_published/v3/")

The sample is made of values; the tables of Gold that belong to them are made here, all other lists are those of the
repository. The files stand in the pretend storage of ops/proof/bucket.py (run.files, storage "lake") and the tables in
the pretend catalog of ops/proof/tables.py (run.tables.held). Only the reading of the dbt project is left out (it takes
half a minute): manifest.json has no measures. As long as ops/steps.py is not there, the steps with "after:
gold.publish" of warehouse/publish_parts/steps.yaml are started here, in their order, as that file will do it. And as
long as warehouse/publish_parts/set.py is not there, a small copy of it by its agreed names writes the list of the set.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager, nullcontext
from datetime import UTC, date, datetime
from hashlib import sha256
import importlib
import json
from pathlib import Path
import struct
from typing import Any
from unittest import mock

import duckdb
import pyarrow as pa
import yaml

from ops.proof.bucket import bucket
from ops.proof.stand_in import stand_in
from ops.proof.tables import tables

ROOT = Path(__file__).resolve().parents[2]
SET = "warehouse/publish_parts/set.py"
STEPS = "warehouse/publish_parts/steps.yaml"
LISTS = ("kpi", "kpi_measure", "domain", "unit", "licence", "topic", "topic_kpi", "news_outlet", "release_calendar")
AREAS = {"country": 1, "wojewodztwo": 16, "powiat": 380, "gmina": 2479}
UNITS = {"country": "kraj"}
WORDS = {"A": "annual", "S": "semiannual", "Q": "quarterly", "M": "monthly", "D": "daily"}
TEXT = pa.string()


def _of_publishing(every: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
    """The steps without those of other parts that follow gold.publish: they write tables, and here is no store."""

    def steps(root: Path | None = None) -> dict[str, Any]:
        own = str(Path(STEPS).parent)
        return {n: s for n, s in every(root).items() if s.after != "gold.publish" or s.file.startswith(own)}

    return steps


def day_of(period: str) -> date:
    """The first day of "2026", "2026-S2", "2026-Q3", "2026-11" or "2026-11-05"."""
    year, _, rest = period.partition("-")
    if rest[:1] in ("S", "Q"):
        return date(int(year), 1 + (int(rest[1:]) - 1) * (6 if rest[0] == "S" else 3), 1)
    month, _, day = rest.partition("-")
    return date(int(year), int(month or 1), int(day or 1))


def frequency_of(period: str) -> str:
    """The letter of the frequency of a period."""
    return {4: "A", 10: "D"}.get(len(period)) or (period[5] if period[5] in "SQ" else "M")


def value(kpi: str, measure: str, area: str, period: str, number: float, status: str = "ok", **sex: str) -> dict:
    """One value; the source is the first part of the measure. sex="F" makes a value of a breakdown."""
    return {"kpi": kpi, "measure": measure, "area": area, "period": period, "value": number, "status": status, **sex}


ALWAYS = value("gini", "eurostat:ILC_DI12:%:GINI_HND", "PL", "2025", 26.3)  # a draft; the second form needs one KPI


def _square(number: int) -> bytes:
    x, y = 14 + number % 60 * 0.15, 49 + number // 60 * 0.12
    points = [(x, y), (x + 0.1, y), (x + 0.1, y + 0.1), (x, y + 0.1), (x, y)]
    return struct.pack("<BIII", 1, 3, 1, 5) + b"".join(struct.pack("<dd", *point) for point in points)


def gold(values: Iterable[dict], units: dict[str, str] | None = None) -> dict[str, Any]:
    """The tables that warehouse/kpi.py reads, for these values. units: measure to the unit the publisher uses."""
    from warehouse.publish import seed

    values = list(values)
    of_kpi = {row["kpi_key"]: row["unit_key"] for row in seed("kpi")}
    units = {item["measure"]: of_kpi.get(item["kpi"], "pct") for item in values} | (units or {})
    measures = {item["measure"]: item["kpi"] for item in values}
    used: dict[str, set[str]] = {}
    facts: dict[str, list[dict[str, Any]]] = {}
    series, breakdowns = {}, {}
    for item in values:
        source, letter, sex = item["measure"].split(":")[0], frequency_of(item["period"]), item.get("sex")
        used.setdefault(item["measure"], set()).add(letter)
        key = "|".join((item["measure"], item["area"], letter, sex or ""))
        series[key] = {"series_key": key, "measure_key": item["measure"], "breakdown_sk": f"b{sex}", "is_total": True}
        breakdowns[sex] = {"breakdown_sk": f"b{sex}", "dataset_key": "sample", "slot_1_code": sex}
        facts.setdefault(f"gold.fact_labour_market_{WORDS[letter]}", []).append(
            {
                "series_key": key,
                "measure_key": item["measure"],
                "geography_key": item["area"],
                "date_key": day_of(item["period"]),
                "frequency": letter,
                "value": float(item["value"]),
                "observation_status_key": item["status"],
                "source_system": source,
                "gold_block": f"curated:poc_build_{source}",
            }
        )
    days = sorted({row["date_key"] for rows in facts.values() for row in rows})
    slots = pa.schema(
        [(name, TEXT) for name in ("breakdown_sk", "dataset_key", *(f"slot_{n}_code" for n in range(1, 9)))]
    )
    bridge = pa.schema([(name, TEXT) for name in ("kpi_key", "measure_key", "definition", "target_unit_key")])
    bridge = bridge.append(pa.field("ratio", pa.float64()))
    names = {key: {"kpi_key": kpi, "measure_key": key, "definition": ""} for key, kpi in measures.items()}
    return {
        **facts,
        "gold.bridge_kpi_measure": pa.Table.from_pylist(list(names.values()), bridge),
        "gold.dim_indicator": [
            {"measure_key": key, "subject_area": "labour_market", "frequencies": f"|{'|'.join(sorted(used[key]))}|"}
            for key in measures
        ],
        "gold.dim_series": list(series.values()),
        "gold.dim_breakdown": pa.Table.from_pylist(list(breakdowns.values()), slots),
        "gold.dim_breakdown_slot": [{"dataset_key": "sample", "slot": 1, "dimension_id": "sex"}],
        "gold.dim_measure": [{"measure_key": key, "measure_name": key, "unit_key": units[key]} for key in measures],
        "gold.dim_geography": _areas({item["area"] for item in values}),
        "gold.dim_calendar": [{"date_key": day, "year": day.year, "month_label": f"{day:%Y-%m}"} for day in days],
    }


def rows_of(kpi: str, values: Iterable[dict], units: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """The rows of one KPI as warehouse/kpi.py gives them for these values."""
    from warehouse import kpi as program

    held = {name.removeprefix("gold."): rows for name, rows in gold(values, units).items()}
    inputs = {name: rows if isinstance(rows, pa.Table) else pa.Table.from_pylist(rows) for name, rows in held.items()}
    return list(program.rows(inputs, {kpi})[kpi].to_pylist())


def count_decimals(values: list[str], unit: str, calculated: bool) -> int:
    """Stands in for warehouse/kpi_rules/decimals.py."""
    return max((len(text.partition(".")[2]) for text in values), default=0)


def one_terms(source: str, dataset: str = "", area: str = "", **_: Any) -> dict[str, Any] | None:
    """Stands in for ops/access/terms_for.py: everything may be used, only TR and US not for business."""
    link = "https://example.org/terms"
    return {"key": "cc_by_4_0", "url": link, "commercial": area not in ("TR", "US"), "owner": ""}


def one_credit(source: str, taken: str, changed: str = "", dataset: str = "", area: str = "") -> dict[str, str]:
    """Stands in for ops/access/credit.py."""
    more = f", {changed}" if changed else ""
    return {"pl": f"Źródło: {source}, pobrano {taken}{more}", "en": f"Source: {source}, downloaded {taken}{more}"}


def group_today(name: str, project: Any = None) -> str:
    """The group in which a table stands today."""
    return "silver" if name in ("releases", "prg_units") else "gold"


def table_today(name: str, project: Any = None) -> str:
    """The table with its group."""
    return f"{group_today(name)}.{name}"


@contextmanager
def rules(
    published: Iterable[str] = ("unemployment_rate",),
    terms: Any = one_terms,
    credit: Any = one_credit,
    records: Any = lambda since="": [],
) -> Any:
    """The rules that other parts give to publishing, by their agreed names, simple and always the same."""
    names = set(published)
    with (
        stand_in("ops.access.terms_for", terms_for=terms),
        stand_in("ops.access.credit", credit=credit),
        stand_in("warehouse.kpi_rules.decimals", decimals=count_decimals),
        stand_in("warehouse.kpi_rules.status", published=lambda: names),
        stand_in("warehouse.quality.corrections", records=records),
        stand_in("warehouse.build_parts.table_group", group=group_today, table=table_today),
    ):
        yield


def _areas(used: set[str]) -> pa.Table:
    held = {key for level in AREAS for key in _codes(level)}
    rows = [
        {"geography_key": key, "name": key, "name_pl": key, "name_en": key, "level_name": level, "country_key": "PL"}
        | {"parent_key": {"powiat": "TERC:02", "gmina": "TERC:0001"}.get(level, "PL")}
        for level in AREAS
        for key in _codes(level)
    ]
    rows += [
        {"geography_key": key, "name": key, "name_pl": key, "name_en": key, "level_name": "country", "country_key": key}
        for key in sorted(used - held)
    ]
    columns = (
        "geography_key",
        "name",
        "name_pl",
        "name_en",
        "level_name",
        "country_key",
        "wojewodztwo_key",
        "parent_key",
    )
    return pa.Table.from_pylist(rows, pa.schema([(name, TEXT) for name in columns]))


def _codes(level: str) -> list[str]:
    if level == "country":
        return ["PL"]
    if level == "wojewodztwo":
        return [f"TERC:{number * 2:02d}" for number in range(1, 17)]
    width = 4 if level == "powiat" else 7
    return [f"TERC:{number:0{width}d}" for number in range(1, AREAS[level] + 1)]


def _others(checked: dict[str, datetime]) -> dict[str, Any]:
    """The other tables that a publishing run reads."""
    from warehouse.publish import seed

    sources = seed("source")
    known = [
        {"source": row["source_key"], "checked_at": datetime(2026, 12, 27, 5, tzinfo=UTC), "published_version": ""}
        for row in sources
    ]
    known += [{"source": source, "checked_at": stamp, "published_version": ""} for source, stamp in checked.items()]
    borders = [
        {
            "unit_level": UNITS.get(level, level),
            "teryt_code": key.removeprefix("TERC:"),
            "geometry_wkb": _square(number),
        }
        for level in AREAS
        for number, key in enumerate(_codes(level))
    ]
    text = lambda *names: pa.schema([(name, TEXT) for name in names])  # noqa: E731
    rank = [("topic_key", TEXT), ("period", TEXT), ("rank", pa.int64()), ("score", pa.float64()), ("trend", TEXT)]
    rank += [(name, pa.float64()) for name in ("z_news", "z_volume", "z_attention")] + [("window_to", pa.date32())]
    matches = [(name, TEXT) for name in ("topic_key", "title", "url", "outlet_key", "lang", "headline_id")]
    matches += [("published_at", pa.timestamp("us", tz="UTC")), ("day", pa.date32())]
    releases = [("release_date", pa.date32()), ("tentative", pa.bool_())]
    releases += [(name, TEXT) for name in ("release_id", "publisher", "title", "url", "kpi_keys")]
    return {
        **{f"gold.{name}": pa.Table.from_pylist(seed(name)) for name in (*LISTS, "kpi_v2_map", "release_kpi")},
        "gold.kpi_dimension": text("kpi_key", "dimension_key").empty_table(),
        "gold.dim_source": [
            {"source_system": row["source_key"], **row, "is_special": False, "is_inferred": False} for row in sources
        ],
        "gold.coverage": known,
        "gold.topic_rank": pa.schema(rank).empty_table(),
        "gold.topic_matches": pa.schema(matches).empty_table(),
        "silver.releases": pa.schema(releases).empty_table(),
        "gold.bridge_release_kpi": text("release_id", "kpi_key").empty_table(),
        "silver.prg_units": borders,
    }


class Set:
    """Stands in for warehouse/publish_parts/set.py: writes the files and the list, and never removes any."""

    FOLDER, LIST, HOURS = "06_published/v3/", "06_published/v3/set.json", 24

    def __init__(self, files: Any) -> None:
        self._files, self._new, self._broken = files, dict[str, bytes](), False

    def name(self, file: str, body: bytes) -> str:
        """The name made from the content."""
        stem, _, ending = file.rpartition(".")
        return f"{stem}.{sha256(body).hexdigest()[:16]}.{ending}"

    @contextmanager
    def part(self, title: str) -> Iterator[Callable[[str, bytes], str]]:
        """Gives add(file, body)."""

        def add(file: str, body: bytes) -> str:
            self._new[file] = body
            self._files.put("lake", self.FOLDER + self.name(file, body), body)
            return self.FOLDER + self.name(file, body)

        try:
            yield add
        except BaseException:
            self._broken = True
            raise

    def current(self) -> dict[str, Any]:
        """The list."""
        if self.LIST not in self._files.keys("lake", self.LIST):
            return {"version": 3, "made": "", "files": [], "left": []}
        return dict(json.loads(self._files.body("lake", self.LIST)))

    def read(self, file: str) -> bytes | None:
        """The content of a file of the list."""
        names = [entry["name"] for entry in self.current()["files"] if entry["file"] == file]
        return self._files.body("lake", self.FOLDER + names[0]) if names else None

    def main(self) -> int:
        """Writes the list."""
        broken, self._broken, new = self._broken, False, dict(self._new)
        self._new.clear()
        if broken:
            return 1
        entries = [
            {"file": file, "name": self.name(file, body), "bytes": len(body), "sha256": sha256(body).hexdigest()}
            for file, body in sorted(new.items())
        ]
        listed = {"version": 3, "made": f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}", "files": entries, "left": []}
        self._files.put("lake", self.LIST, json.dumps(listed).encode())
        return 0


class Publishing(AbstractContextManager["Publishing"]):
    """The storage, the tables and the command."""

    def __init__(
        self, values: Iterable[dict], units: dict[str, str] | None = None, checked: dict[str, datetime] | None = None
    ) -> None:
        self._values, self._units, self._checked = list(values), units, checked or {}
        self._open = ExitStack()

    def __enter__(self) -> Publishing:
        duckdb.execute("INSTALL spatial")  # publishing loads this part of DuckDB; bucket() closes the way out
        self.files = self._open.enter_context(bucket())
        self.tables = self._open.enter_context(tables({}))
        self.fill(self._values, self._units)
        self._set = None
        if not (ROOT / SET).exists():
            self._set = Set(self.files)
            names = ("FOLDER", "LIST", "HOURS", "name", "part", "current", "read", "main")
            given = {name: getattr(self._set, name) for name in names}
            self._open.enter_context(stand_in("warehouse.publish_parts.set", **given))
        stamp = {"version": 1, "generated_at": "2026-12-27T05:00:00Z", "metrics": []}
        self._open.enter_context(mock.patch("time.sleep"))
        quick = getattr(yaml, "CSafeLoader", yaml.SafeLoader)  # the same loader in C: 1,600 files are read in a run
        self._open.enter_context(mock.patch.object(yaml, "safe_load", lambda text: yaml.load(text, Loader=quick)))
        self._open.enter_context(mock.patch("warehouse.changed.manifest"))
        self._open.enter_context(mock.patch("warehouse.catalog.manifest", lambda: stamp))
        self._open.enter_context(mock.patch("warehouse.catalog.build", lambda: {"counts": {"tables": 0}}))
        return self

    def __exit__(self, *fault: Any) -> None:
        self._open.__exit__(*fault)

    def fill(self, values: Iterable[dict], units: dict[str, str] | None = None) -> None:
        """Puts these values into the tables instead of those before."""
        held = {**_others(self._checked), **gold([*values, ALWAYS], units)}
        self.tables.held.clear()
        self.tables.held.update(
            {name: rows if isinstance(rows, pa.Table) else pa.Table.from_pylist(rows) for name, rows in held.items()}
        )

    def start(self) -> int:
        """The command of the pipeline; the answer is the number with which it ends."""
        import run

        there = (ROOT / "ops" / "steps.py").exists()
        with mock.patch.object(run.steps, "steps", _of_publishing(run.steps.steps)) if there else nullcontext():
            ended = run.main(["activity", "--source", "platform", "--activity", "gold.publish"])
        if not ended and not there:
            ended = self._follow()
        return ended or (self._set.main() if self._set else 0)

    def _follow(self) -> int:
        """The steps after gold.publish."""
        path = ROOT / STEPS
        answers = []
        for line in (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).values() if path.exists() else ():
            if isinstance(line, dict) and line.get("after") == "gold.publish":
                module, _, function = line["run"].partition(":")
                if (ROOT / f"{module.replace('.', '/')}.py").exists():
                    answers.append(getattr(importlib.import_module(module), function)() or 0)
        return next((answer for answer in answers if answer), 0)

    def in_set(self, file: str) -> str:
        """Says named in v3/set.json when the list names the file and it is there with that size and SHA-256."""
        listed = self.json(Set.LIST)["files"] if Set.LIST in self.keys() else []
        for entry in listed:
            if entry["file"] == file:
                body = self.body(Set.FOLDER + entry["name"])
                good = (len(body), sha256(body).hexdigest()) == (entry["bytes"], entry["sha256"])
                return "named in v3/set.json" if good else f"{file} is not what the list says"
        return f"v3/set.json names {[entry['file'] for entry in listed]}"

    def v3(self, file: str) -> Any:
        """The content of a JSON file of the set, by its plain name; the list of names when it is not there."""
        listed = self.json(Set.LIST)["files"] if Set.LIST in self.keys() else []
        names = {entry["file"]: entry["name"] for entry in listed}
        return self.json(Set.FOLDER + names[file]) if file in names else f"only {sorted(names)}"

    def keys(self, prefix: str = "06_published/") -> list[str]:
        """The names of the files."""
        return self.files.keys("lake", prefix)

    def body(self, key: str) -> bytes:
        """The content of a file."""
        return self.files.body("lake", key)

    def json(self, key: str) -> Any:
        """The content of a JSON file."""
        return json.loads(self.body(key))
