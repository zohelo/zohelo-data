"""Scenario check of ACCESS-006: terms per dataset and area.

Written by the architect before the code. ops/access/terms_for.py holds the agreed name terms_for and takes the terms of
the source from ops/access/terms.py (of_source, ACCESS-005; a stand-in gives them here). ops/access/terms_exceptions.csv
is agreed: copy .assembly/agreed/ops/access/terms_exceptions.csv as it stands. The facts in it were read on 27 Dec 2026
at Eurostat itself: the copyright notice allows commercial use of data of the EU, of EFTA and of official candidate
countries, so of Turkey too, and not of other countries such as the United States or Japan; the owners of the datasets
are the "source institutions" that Eurostat names for each dataset.

A row counts for a question when source_system is the same, the dataset is the same or the row names none (small and
capital letters are the same), and the area fits. areas is empty (every area) or beginnings of codes divided by spaces;
"not " in front turns it round. A row with areas does not count when no area is asked for. commercial of the answer is
False when one of these rows says "false" or when "commercial_ok" of the source is not "true"; owner is the owner of the
first of these rows that names one, else "". All other fields are those of the source.

strictest(sources) is for our own calculations: terms that do not allow commercial use are stricter than those with
share_alike "true", and these are stricter than all others. Of equally strict ones the first source counts.
"""

from __future__ import annotations

import csv
import importlib
from pathlib import Path
import tempfile
from typing import Any

from ops.proof.cases import Cases
from ops.proof.stand_in import stand_in

PROVES = ["ops/access/terms_for.py", "ops/access/terms_exceptions.csv"]
OK = {"eurostat": "true", "nbp": "true", "gus_dbw": "false", "osm": "true"}
HEADER = ("source_system", "dataset", "areas", "commercial", "owner")


def of_source(source: str, root: object = None) -> dict[str, Any] | None:
    """The terms of four sources; None for any other."""
    if source not in OK:
        return None
    return {
        "key": f"terms_{source}",
        "commercial_ok": OK[source],
        "share_alike": str(source == "osm").lower(),
        "credit_en": source,
    }


def ask(*question: str, rows: tuple[tuple[str, ...], ...] = ()) -> Any:
    """The terms for a question, from the list of the repository or from these rows."""
    with stand_in("ops.access.terms", of_source=of_source):
        terms_for = importlib.import_module("ops.access.terms_for").terms_for
        if not rows:
            return terms_for(*question)
        with tempfile.TemporaryDirectory() as place:
            path = Path(place) / "ops/access/terms_exceptions.csv"
            path.parent.mkdir(parents=True)
            with path.open("w", encoding="utf-8", newline="") as file:
                csv.writer(file).writerows([HEADER, *rows])
            return terms_for(*question, root=Path(place))


def made_from(*sources: str) -> dict[str, Any] | None:
    """The terms of a value made from these sources."""
    with stand_in("ops.access.terms", of_source=of_source):
        found = importlib.import_module("ops.access.terms_for").strictest(list(sources))
        return dict(found) if found else None


def made_words(*sources: str) -> str:
    """The same in words."""
    found = made_from(*sources)
    return "none" if found is None else "allowed" if found["commercial"] else "not allowed"


def allowed(*question: str, rows: tuple[tuple[str, ...], ...] = ()) -> str:
    """The answer about commercial use, in words, with the owner when one is named."""
    found = ask(*question, rows=rows)
    words = {True: "allowed", False: "not allowed"}[found["commercial"]]
    return f"{words}, {found['owner']}" if found["owner"] else words


def named(dataset: str) -> str:
    """A dataset of the list is not allowed, whatever the area, and its owner is named."""
    found = allowed("eurostat", dataset, "PL")
    right = found == "not allowed, European Central Bank (ECB)" and allowed("eurostat", dataset) == found
    return "not allowed, owner named" if right else found


def main() -> int:
    """All scenarios of ACCESS-006."""
    cases = Cases()
    one = "S-ACCESS-006-1"
    cases.same(one, "NAMA_10_GDP, PL", found=lambda: allowed("eurostat", "NAMA_10_GDP", "PL"), expected="allowed")
    inside = ("PL21", "DEA1", "EL30", "EU27_2020", "EA20", "NO", "CH", "TR", "UA", "ME", "")
    for area in inside:
        found = lambda code=area: allowed("eurostat", "NAMA_10_GDP", code)  # noqa: E731
        cases.same(one, f"NAMA_10_GDP, {area or 'no area'}", found=found, expected="allowed")

    two = "S-ACCESS-006-2"
    for area in ("US", "JP", "CN_X_HK", "UK", "UKC1", "WORLD"):
        found = lambda code=area: allowed("eurostat", "NAMA_10_GDP", code)  # noqa: E731
        cases.same(two, f"NAMA_10_GDP, {area}", found=found, expected="not allowed")

    three = "S-ACCESS-006-3"
    cases.same(three, "dataset on the list", found=lambda: named("TIPSBD10"), expected="not allowed, owner named")
    cases.same(three, "small letters", found=lambda: named("tipsbd10"), expected="not allowed, owner named")
    both = (("eurostat", "", "not PL", "false", ""), ("eurostat", "A", "", "true", "Owner A"))
    cases.same(
        three,
        "an area that is not allowed stays so",
        found=lambda: allowed("eurostat", "A", "US", rows=both),
        expected="not allowed, Owner A",
    )
    cases.same(
        three,
        "an owner who allows it",
        found=lambda: allowed("eurostat", "A", "PL", rows=both),
        expected="allowed, Owner A",
    )
    only = (("eurostat", "", "TR US", "false", ""),)
    cases.same(
        three, "a list of areas", found=lambda: allowed("eurostat", "A", "US", rows=only), expected="not allowed"
    )
    cases.same(three, "not in the list", found=lambda: allowed("eurostat", "A", "PL", rows=only), expected="allowed")

    four = "S-ACCESS-006-4"
    own = {**(of_source("nbp") or {}), "commercial": True, "owner": ""}
    name = {"terms_nbp": "terms of NBP"}
    cases.same(four, "NBP rates", found=lambda: name.get(ask("nbp", "rates")["key"]), expected="terms of NBP")
    cases.same(four, "all fields of the source", found=lambda: ask("nbp", "rates", "PL"), expected=own)
    cases.same(four, "TIPSBD10 of another source", found=lambda: allowed("nbp", "TIPSBD10", "US"), expected="allowed")
    cases.same(four, "a source that forbids it", found=lambda: allowed("gus_dbw", "x"), expected="not allowed")
    cases.same(four, "terms that are not settled", found=lambda: ask("lost", "x"), expected=None)

    five = "S-ACCESS-006-5"
    two_words = "NBP and a source that forbids commercial use"
    cases.same(five, two_words, found=lambda: made_words("nbp", "gus_dbw"), expected="not allowed")
    lost = "NBP and a source without settled terms"
    cases.same(five, lost, found=lambda: made_words("nbp", "lost"), expected="none")
    cases.same(
        five,
        "whose terms count",
        found=lambda: [
            (made_from(*sources) or {}).get("key")
            for sources in (("nbp", "eurostat"), ("nbp", "osm"), ("osm", "gus_dbw"), ("nbp",), ())
        ],
        expected=["terms_nbp", "terms_osm", "terms_gus_dbw", "terms_nbp", None],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
