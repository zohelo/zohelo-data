"""Scenario check of FACTS-023: Gold holds facts, shared dimensions, dimensions of one source and bridges, nothing else.

Written by the architect before the change. The issues before this one removed, renamed or moved the old tables. Here:

ops/gold_shape.yaml
    grandfathered.untyped is `{}`. The comment above it says that nothing may be added again.
    conformed_dimensions also has breakdown, breakdown_member, breakdown_slot, concept, frequency, observation_status
    and series: they are shared by the facts of all sources, and their tables keep these names.
warehouse/models/gold/_gold.yml
    every shared dimension built in warehouse/models/gold says so: `config: {meta: {table_type: conformed_dimension}}`.
    The bridge that stands there says it already.
docs/gold-coverage.md
    the text is ready in .assembly/proof/docs/gold-coverage.md.patch.FACTS-023.

A table of Gold is a model or list that dbt writes to the group gold. A table is known by the name it has in the store;
the name of its file does not matter. The names: fact_<subject>[_<part>][_<frequency>] with a subject of
warehouse/seeds/subject_area.csv, dim_<shared name>, dim_<source>_<name>, bridge_<from>_<to>.
"""

from __future__ import annotations

import csv
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.removed import Project
from ops.proof.store import environment

ROOT = Path(__file__).resolve().parents[3]
PROVES = ["ops/gold_shape.yaml", "warehouse/models/gold/_gold.yml", "docs/gold-coverage.md"]
SHAPE = ROOT / PROVES[0]
KINDS = ("fact_<subject>", "dim_<conformed>", "dim_<source>_<name>", "bridge_<from>_<to>")
# Runs the rule wherever it stands: in ops/repo_check.py, or in a file of ops/checks after that one was divided.
RULE = """
import importlib, pathlib, subprocess
names = ["ops.repo_check", *(f"ops.checks.{p.stem}" for p in sorted(pathlib.Path("ops/checks").glob("[a-z]*.py")))]
rule = next(m.gold_shape for m in map(importlib.import_module, names) if hasattr(m, "gold_shape"))
listed = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout
print("\\n".join("FAULT " + " ".join(text.split()) for text in rule([pathlib.Path(p) for p in listed.splitlines()])))
"""
# The tables that had a line as exception on 27 December 2026.
OLD_NAMES = """
cez_medicinal_product cez_pharmacy cez_wholesaler company_uk_poland_origin dim_dataset dim_dimension esef_filing
esef_financial_fact esef_issuer filing_gpw_ebi filing_knf_espi gddkia_mop_rest_area geo_neighbour geo_unit
geo_unit_wikidata government_drafts indicator_additivity indicator_subject institution_openalex knf_supervised_entity
knf_warning kpi kpi_dimension kpi_measure kpi_v2_map krs_entity legal_acts licence measure_name
nfz_contracts_agreement nfz_contracts_provider nid_monument_register open_data_datasets_pl parliament_sejm_mps
parliament_sejm_prints parliament_sejm_sitting_days parliament_sejm_votings pig_borehole pig_midas_deposit
pig_midas_mining_area pig_midas_mining_terrain pkw_elections poc_dim_age poc_dim_breakdown poc_dim_breakdown_member
poc_dim_breakdown_slot poc_dim_calendar poc_dim_concept poc_dim_frequency poc_dim_geography poc_dim_indicator
poc_dim_measure poc_dim_observation_status poc_dim_protected_area poc_dim_series poc_dim_sex poc_dim_source
poc_dim_unit poc_measure_catalog poc_measure_dimensions prng_object radon_institution radon_study_programme
rspo_institution sdds_release senate_sitting_days senate_votes source ted_notice teryt_locality topic_daily
topic_matches topic_quality topic_rank transit_routes_gtfs_gdansk transit_routes_gtfs_krakow
transit_routes_gtfs_poznan transit_routes_gtfs_wroclaw transit_stops_gtfs_gdansk transit_stops_gtfs_krakow
transit_stops_gtfs_poznan transit_stops_gtfs_wroclaw unit unit_decimals unit_map uokik_decision uzp_bzp_notice
wody_polskie_apgw_groundwater_body wody_polskie_apgw_planning_unit wody_polskie_apgw_surface_water_body
"""


def page() -> bool:
    """Whether the page about Gold names the four kinds and says that there are no exceptions."""
    text = " ".join((ROOT / PROVES[2]).read_text(encoding="utf-8").split())
    names = ("fact_<subject>", "dim_<name>", "dim_<source>_<name>", "bridge_<from>_<to>")
    return all(f"`{name}" in text for name in names) and "There is no list of exceptions any more" in text


def exceptions() -> dict[str, str]:
    """The list of old exceptions."""
    found: dict[str, str] = yaml.safe_load(SHAPE.read_text(encoding="utf-8"))["grandfathered"]["untyped"]
    return found


class Gold:
    """The tables that dbt writes to the group gold."""

    def __init__(self, project: Project) -> None:
        self.project = project

    def tables(self) -> dict[str, Any]:
        """What each table says about its kind, by the name of the table."""
        nodes = self.project.nodes
        if not nodes:
            raise ValueError(self.project.printed[-300:])
        return {
            node["alias"]: node["config"]["meta"].get("table_type")
            for node in nodes.values()
            if node["resource_type"] in ("model", "seed") and node["schema"] == "gold"
        }

    def others(self) -> str:
        """Tables whose name is of no kind, or that do not say their kind."""
        wrong = sorted(name for name, said in self.tables().items() if said is None or said != kind(name))
        return f"{len(wrong)} others" + (f": {', '.join(wrong)}" if wrong else "")

    def left(self) -> str:
        """Tables with a line as exception yesterday that still stand in Gold under that name."""
        left = sorted(set(OLD_NAMES.split()) & set(self.tables()))
        return f"{len(left)} left" + (f": {', '.join(left)}" if left else "")


def kind(table: str) -> str | None:
    """The kind that a name stands for."""
    first, _, rest = table.partition("_")
    if first == "fact":
        with (ROOT / "warehouse/seeds/subject_area.csv").open(encoding="utf-8", newline="") as file:
            subjects = [row["subject_area"] for row in csv.DictReader(file)]
        return "fact" if any(f"{rest}_".startswith(f"{subject}_") for subject in subjects) else None
    if first == "bridge":
        return "bridge" if "_" in rest else None
    if first != "dim":
        return None
    if rest in yaml.safe_load(SHAPE.read_text(encoding="utf-8"))["conformed_dimensions"]:
        return "conformed_dimension"
    sources = [path.stem for path in (ROOT / "ingestion/sources").glob("*.yaml")]
    return "source_dimension" if any(rest.startswith(f"{source}_") for source in sources) else None


class Copy:
    """A copy of the repository in which a pull request changes something."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
        packed = subprocess.run(
            ["tar", "--null", "--ignore-failed-read", "-T", "-", "-cf", "-"],
            cwd=ROOT,
            input=names,
            capture_output=True,
            check=False,
        )
        subprocess.run(["tar", "-xf", "-"], cwd=folder, input=packed.stdout, check=True)
        self._git("init", "-q")
        self._git("add", "-A")
        self._git("-c", "user.name=proof", "-c", "user.email=proof@example.org", "commit", "-qm", "before")
        self._git("update-ref", "refs/remotes/origin/main", "HEAD")

    def _git(self, *words: str) -> None:
        subprocess.run(["git", *words], cwd=self.folder, check=True, capture_output=True)

    def faults(self) -> list[str]:
        """What the rule says now."""
        self._git("add", "-A")
        seen = {**environment(), "PYTHONPATH": str(self.folder)}
        done = subprocess.run(
            [sys.executable, "-c", RULE], cwd=self.folder, env=seen, capture_output=True, text=True, check=False
        )
        if done.returncode:
            return [f"the check broke off: {done.stderr[-300:]}"]
        return [line.removeprefix("FAULT ") for line in done.stdout.splitlines() if line.startswith("FAULT ")]

    def write(self, path: str, text: str) -> None:
        """One file of the pull request."""
        (self.folder / path).write_text(text, encoding="utf-8")

    def change(self, more: dict[str, str]) -> None:
        """Adds names to the list of exceptions."""
        spec = yaml.safe_load(SHAPE.read_text(encoding="utf-8"))
        spec["grandfathered"]["untyped"] = {**exceptions(), **more}
        self.write(PROVES[0], yaml.safe_dump(spec, allow_unicode=True))


def answer(faults: list[str], *words: str) -> str:
    """Refused, when exactly one fault has these words; and how many old exceptions are still allowed beside it."""
    if len([fault for fault in faults if all(word in fault for word in words)]) != 1:
        return f"not refused: {faults}"
    return "refused" + (f", but {len(exceptions())} old exceptions are allowed" if exceptions() else "")


def new_exception(copy: Copy) -> str:
    """A pull request adds a name to the list."""
    copy.change({"my_exception": "dim_person (P5)"})
    return answer(copy.faults(), "my_exception", "not on the base branch's list")


def new_table(copy: Copy) -> str:
    """A pull request adds a table of none of the four kinds."""
    copy.change({})
    copy.write("warehouse/models/gold/my_table.sql", "{# A new table. #}\nselect 1 as lei\n")
    copy.write(
        "warehouse/models/gold/_my_table.yml",
        "version: 2\n\nmodels:\n  - name: my_table\n    columns:\n      - name: lei\n",
    )
    return answer(copy.faults(), "my_table", *KINDS)


def main() -> int:
    """The five scenarios of FACTS-023."""
    cases, gold = Cases(), Gold(Project())
    cases.same("S-FACTS-023-1", "all tables", found=gold.others, expected="0 others")
    cases.same("S-FACTS-023-1", "the page about Gold names the four kinds", found=page, expected=True)
    cases.same("S-FACTS-023-2", "untyped", found=lambda: str(exceptions()), expected="{}")
    with tempfile.TemporaryDirectory() as folder:
        copy = Copy(Path(folder))
        cases.same("S-FACTS-023-3", "a new exception", found=lambda: new_exception(copy), expected="refused")
        cases.same("S-FACTS-023-4", "gold.my_table", found=lambda: new_table(copy), expected="refused")
    cases.same("S-FACTS-023-5", "tables with a line yesterday", found=gold.left, expected="0 left")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
