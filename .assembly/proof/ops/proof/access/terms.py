"""Scenario check of ACCESS-005: one list of terms.

Written by the architect before the code. ops/access/terms.py holds the agreed names terms, of_source and
check_pull_request; root is the folder of the repository, left out for this one. The files under root:

  warehouse/seed_rows/licence/*.csv    the list of terms:
                                       licence_key,name,url,attribution_text,commercial_ok,share_alike
  warehouse/seed_rows/source/*.csv     the sources; source_key and licence_key link a source to its terms
  ops/access/credit_terms.csv          licence_key,credit_pl,credit_en,changes_must_be_stated ("true" or "false").
                                       Copy it as it stands in .assembly/agreed/ops/access/credit_terms.csv
  ingestion/register/*.yaml            the register. Under "licence" only "notes" may stand (how the terms were found);
                                       any other field there repeats the terms

The key "unresolved" means that the terms are not settled: it needs no credit line and terms() leaves it out. of_source
gives None for it, for a source that is not on the list and for a source whose key is not on the list of terms.
"""

from __future__ import annotations

import csv
import importlib
from pathlib import Path
import tempfile
from typing import Any

import yaml

from ops.proof.cases import Cases

PROVES = [
    "ops/access/terms.py",
    "ops/access/credit_terms.csv",
    "warehouse/seed_rows/licence/*",
    "warehouse/seed_rows/source/*",
    "ingestion/register/*",
]
LICENCE = ("licence_key", "name", "url", "attribution_text", "commercial_ok", "share_alike")
CREDIT = ("licence_key", "credit_pl", "credit_en", "changes_must_be_stated")
GUS = ("cc_by_4_0_gus", "Źródło: GUS", "Source: GUS", "true")
CC0 = ("cc0_gleif", "Źródło: GLEIF", "Source: GLEIF", "false")
NOTES = {"notes": "Terms: CC BY 4.0, read 22 Dec 2026."}


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("ops.access.terms")


def table(path: Path, header: tuple[str, ...], *rows: tuple[str, ...]) -> None:
    """Writes a list."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        csv.writer(file, lineterminator="\n").writerows([header, *rows])


def ask(question: Any, credit: tuple[tuple[str, ...], ...] = (GUS, CC0), entry: dict[str, Any] | None = None) -> Any:
    """The answer to a question about a small repository with these credit lines and one entry of the register."""
    with tempfile.TemporaryDirectory() as place:
        root = Path(place)
        lists = root / "warehouse/seed_rows"
        gus = ("cc_by_4_0_gus", "CC BY 4.0 (GUS)", "https://example.org/gus", "Źródło: GUS", "true", "false")
        gleif = ("cc0_gleif", "CC0", "https://example.org/gleif", "Source: GLEIF", "true", "false")
        table(lists / "licence/_shared.csv", LICENCE, gus, ("unresolved", "Not settled", "", "", "false", "false"))
        table(lists / "licence/gleif.csv", LICENCE, gleif)
        sources = [("gus_bdl", "cc_by_4_0_gus"), ("nbp", "unresolved"), ("lost", "no_such_key")]
        table(lists / "source/_shared.csv", ("source_key", "licence_key"), *sources)
        table(lists / "source/gleif.csv", ("source_key", "licence_key"), ("gleif", "cc0_gleif"))
        table(root / "ops/access/credit_terms.csv", CREDIT, *credit)
        register = root / "ingestion/register/plg-001.yaml"
        register.parent.mkdir(parents=True)
        register.write_text(yaml.safe_dump({"id": "PLG-001", "licence": entry or NOTES}), encoding="utf-8")
        return question(root)


def refused(*credit: tuple[str, ...], entry: dict[str, Any] | None = None) -> str:
    """What the check of a pull request says."""
    found = ask(lambda root: program().check_pull_request(root), credit or (GUS, CC0), entry)
    return f"refused: {'; '.join(found)}" if found else "passed"


def published() -> str:
    """Values of a source without settled terms, asked for as publishing does."""
    values = {"nbp": [4.2, 4.3], "gus_bdl": [5.0]}
    settled = ask(lambda root: {name: program().of_source(name, root) for name in values})
    if not settled["gus_bdl"]:
        return "the values of gus_bdl are left out too"
    return f"{len(values['nbp']) if settled['nbp'] else 0} values published, listed as left out"


def stated(key: str) -> str:
    """Whether the credit line has to say that we changed the values."""
    value = ask(lambda root: program().terms(root)[key]["changes_must_be_stated"])
    return {True: '"changed by zohelo-data" is added', False: "nothing is added"}.get(value, str(value))


def both() -> dict[str, Any]:
    """The terms of a source hold the columns of both lists."""
    return dict(ask(lambda root: program().of_source("gus_bdl", root)))


def whole() -> str:
    """The lists of this repository: every key of terms has both credit lines."""
    keys = [row for path in Path("warehouse/seed_rows/licence").glob("*.csv") for row in rows_of(path)]
    found = program().terms()
    settled = {row["licence_key"] for row in keys} - {"unresolved"}
    gaps = [key for key in settled if not (found.get(key, {}).get("credit_pl") and found[key]["credit_en"])]
    return f"missing: {sorted(gaps)[:5]}" if gaps or set(found) != settled else "complete"


def rows_of(path: Path) -> list[dict[str, str]]:
    """The rows of a list."""
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def main() -> int:
    """All scenarios of ACCESS-005."""
    cases = Cases()
    one = "S-ACCESS-005-1"
    empty = "refused: cc_by_4_0_gus: credit_pl"
    cases.same(
        one, "cc_by_4_0_gus without credit_pl", found=lambda: refused((GUS[0], "", *GUS[2:]), CC0), expected=empty
    )
    english = "refused: cc_by_4_0_gus: credit_en"
    cases.same(one, "without credit_en", found=lambda: refused((*GUS[:2], " ", GUS[3]), CC0), expected=english)
    word = "refused: cc_by_4_0_gus: changes_must_be_stated"
    cases.same(one, "a word that is not true or false", found=lambda: refused((*GUS[:3], "yes"), CC0), expected=word)
    cases.same(one, "a key without a row", found=lambda: "cc0_gleif: credit_pl" in refused(GUS), expected=True)
    cases.same(one, "nothing is missing", found=refused, expected="passed")
    cases.same(one, "the lists of this repository", found=whole, expected="complete")
    cases.same(one, "the check of this repository", found=lambda: program().check_pull_request(Path.cwd()), expected=[])

    two = "S-ACCESS-005-2"
    cases.same(two, "source nbp, terms not settled", found=published, expected="0 values published, listed as left out")
    for source in ("nbp", "lost", "unknown"):
        found = lambda name=source: ask(lambda root: program().of_source(name, root))  # noqa: E731
        cases.same(two, f"of_source {source}", found=found, expected=None)

    three = "S-ACCESS-005-3"
    text = {**NOTES, "credit": "Źródło: GUS"}
    said = "refused: write it in the list of terms"
    cases.same(
        three,
        "plg-001.yaml with the text",
        found=lambda: refused(entry=text).replace("plg-001.yaml: ", "", 1),
        expected=said,
    )
    file = ["plg-001.yaml: write it in the list of terms"]
    found = lambda: ask(lambda root: program().check_pull_request(root), entry=text)  # noqa: E731
    cases.same(three, "the file is named", found=found, expected=file)
    cases.same(three, "plg-001.yaml with notes only", found=lambda: refused(entry=NOTES), expected="passed")

    four = "S-ACCESS-005-4"
    cases.same(four, "true", found=lambda: stated("cc_by_4_0_gus"), expected='"changed by zohelo-data" is added')
    cases.same(four, "false", found=lambda: stated("cc0_gleif"), expected="nothing is added")
    every = {
        "key": "cc_by_4_0_gus",
        "licence_key": "cc_by_4_0_gus",
        "name": "CC BY 4.0 (GUS)",
        "url": "https://example.org/gus",
        "attribution_text": "Źródło: GUS",
        "commercial_ok": "true",
        "share_alike": "false",
        "credit_pl": "Źródło: GUS",
        "credit_en": "Source: GUS",
        "changes_must_be_stated": True,
    }
    cases.same(four, "both lists read as one", found=both, expected=every)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
