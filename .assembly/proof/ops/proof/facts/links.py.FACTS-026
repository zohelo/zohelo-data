"""Scenario check of FACTS-025 and FACTS-026: the texts about Gold name no document that will be removed.

Written by the architect before the change. The text of docs/model.md is ready in .assembly/proof/docs/model.md.patch.
In warehouse/models/gold/seed_rows/_seed_rows.yml the description of the list `unit` points to docs/playbook.md; it
points to docs/model.md "Units and measures" instead, where the rule stands, and says the rest as before.

FACTS-026: the text of docs/gold-coverage.md is ready in .assembly/proof/docs/gold-coverage.md.patch; nothing else
changes. The two rules that docs/playbook.md gave to this page stand in the page itself.
"""

from __future__ import annotations

from pathlib import Path
import re

import yaml

from ops.proof.cases import Cases

ROOT = Path(__file__).resolve().parents[3]
PROVES = ["docs/model.md", "warehouse/models/gold/seed_rows/_seed_rows.yml", "docs/gold-coverage.md"]
OLD = re.compile(r"\b(?:team|playbook|gold-poc)\.md|docs/standards|\]\(standards")
MODEL, LISTS, PAGE = (ROOT / path for path in PROVES)


def one_line(text: str) -> str:
    """The text without its line ends."""
    return " ".join(text.split())


def matches() -> str:
    """How often the two files name an old document, with or without its folder."""
    return f"{sum(len(OLD.findall(path.read_text(encoding='utf-8'))) for path in (MODEL, LISTS))} matches"


def units() -> list[bool]:
    """Does the section about units say which unit a KPI gets, and what is never converted?"""
    found = re.search(r"^## Units and measures$.*?(?=^## )", MODEL.read_text(encoding="utf-8"), re.S | re.M)
    text = one_line(found[0]) if found else ""
    return ["the `unit_key` of `kpi_measure.csv`, else the KPI's own" in text, "are never converted" in text]


def description() -> str:
    """What the list of units says about itself, up to its first full stop."""
    models = yaml.safe_load(LISTS.read_text(encoding="utf-8"))["models"]
    text = one_line(next(model["description"] for model in models if model["name"] == "unit"))
    kept = "one unit is `factor` base units" in text and "the per-cent units share the base pct" in text
    return re.split(r"\. ", text)[0] + ("" if kept else ", and the rest is gone")


def dead_links(path: Path) -> list[str]:
    """Links in a document to files that are not there."""
    links = re.findall(r"\]\(([^)#\s]+)", path.read_text(encoding="utf-8"))
    return sorted({link for link in links if "://" not in link and not (path.parent / link).exists()})


def playbook() -> str:
    """How often the page about Gold speaks of the old document, by its file name or in words."""
    return f"{len(re.findall('playbook', PAGE.read_text(encoding='utf-8'), re.I))} matches"


def own_rules() -> list[bool]:
    """Do the two rules stand in the page about Gold?"""
    text = one_line(PAGE.read_text(encoding="utf-8"))
    return [
        "a source with S or W periods needs a new fact model before they enter `fact_*`" in text,
        "through `poc_optional_ref('<model>', '<column>:<type>, …')`: a plain `ref()` makes the map" in text,
    ]


def main() -> int:
    """The scenarios of FACTS-025 and FACTS-026."""
    cases = Cases()
    one = "S-FACTS-025-1"
    cases.same(one, "a search for the old documents in the two files", found=matches, expected="0 matches")
    cases.same(one, "the rule about units stands in docs/model.md", found=units, expected=[True, True])
    cases.same(
        one,
        "the list of units points to it",
        found=description,
        expected='Units of the KPIs (docs/model.md "Units and measures", decision D33)',
    )
    cases.same(one, "links to files that are not there", found=lambda: dead_links(MODEL), expected=[])
    page = "S-FACTS-026-1"
    cases.same(page, "a search for playbook in the page", found=playbook, expected="0 matches")
    cases.same(page, "the rules it needs stand in the page", found=own_rules, expected=[True, True])
    cases.same(page, "links to files that are not there", found=lambda: dead_links(PAGE), expected=[])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
