"""Scenario check of KPI-002: a KPI is complete or a draft.

Written by the architect before the code. The names of warehouse/kpi_rules/complete.py are agreed in
.assembly/agreed/warehouse/kpi_rules/complete.py. What the coder also has to know:

    A part is there when   definition_pl, definition_en are not empty in the list kpi; "unit": unit_key is a row of the
                           list unit; "frequency": frequency_default is one of A S Q M W D H; "subject": subgroup_key
                           is a
                           domain_key of warehouse/seeds/domain.csv with a "."; "series": the list kpi_measure has a row
                           of the KPI; "question": questions.csv has both languages, each one sentence with "?" at
                           its end.
    The lists are read below root (the folder of the repository when it is None): every .csv of
    warehouse/seed_rows/<name>/, warehouse/seeds/domain.csv and warehouse/kpi_rules/questions.csv. missing() of a KPI
    that the list kpi does not have raises LookupError("no KPI <name>").
    Same meaning: the same set of measure_key_pattern in kpi_measure and the same unit_key. A KPI without series has no
    twin. The texts come in the order of the names: "a and b: same meaning", then "<kpi>: <part>" for published KPIs.
    warehouse/kpi_rules/questions.csv has the columns kpi_key,question_en,question_pl and holds QUESTIONS below word for
    word. A question may stand there before its KPI does.
"""

from __future__ import annotations

import csv
import importlib
from pathlib import Path
from typing import Any

from ops.proof.cases import Cases
from ops.proof.lists import kpi, lists, series

PROVES = ["warehouse/kpi_rules/complete.py", "warehouse/kpi_rules/questions.csv"]
ROOT = Path(__file__).resolve().parents[3]
FILE = "warehouse/kpi_rules/questions.csv"
QUESTIONS = {
    "population": ("How many people live here?", "Ile osób tu mieszka?"),
    "gdp_current_prices": (
        "What is the value of everything the economy produced, in the prices of that year?",
        "Jaką wartość ma wszystko, co wytworzyła gospodarka, w cenach danego roku?",
    ),
    "gdp_per_capita": (
        "How much did the economy produce for each person?",
        "Ile gospodarka wytworzyła na jednego mieszkańca?",
    ),
    "gdp_volume_growth": (
        "By how much did the economy grow in a year, without the effect of prices?",
        "O ile gospodarka urosła w ciągu roku, bez wpływu cen?",
    ),
    "gdp_qoq_sa": (
        "By how much did the economy grow since the quarter before, without the effects of prices and seasons?",
        "O ile gospodarka urosła od poprzedniego kwartału, bez wpływu cen i pór roku?",
    ),
    "inflation": (
        "By how much did consumer prices rise in a year, by the measure that is the same in the whole EU?",
        "O ile wzrosły w ciągu roku ceny konsumpcyjne według miary wspólnej dla całej UE?",
    ),
    "cpi_annual_rate": (
        "By how much did consumer prices rise in a year, by the national measure?",
        "O ile wzrosły w ciągu roku ceny konsumpcyjne według miary krajowej?",
    ),
    "core_inflation": (
        "By how much did consumer prices rise in a year, without food and energy?",
        "O ile wzrosły w ciągu roku ceny konsumpcyjne bez żywności i energii?",
    ),
    "unemployment_rate": (
        "What share of the labour force has no job and is looking for one, by the labour force survey?",
        "Jaka część aktywnych zawodowo nie ma pracy i jej szuka, według badania aktywności ekonomicznej ludności?",
    ),
    "registered_unemployment_rate": (
        "What share of people who could work are registered as unemployed?",
        "Jaka część osób, które mogłyby pracować, jest zarejestrowana jako bezrobotni?",
    ),
    "real_wage_growth": (
        "By how much can an average wage buy more than a year before?",
        "O ile więcej można kupić za przeciętną płacę niż rok wcześniej?",
    ),
    "fx_rate": (
        "How many zlotys does one unit of a foreign currency cost?",
        "Ile złotych kosztuje jednostka waluty obcej?",
    ),
    "nbp_reference_rate": (
        "What is the main interest rate of the National Bank of Poland?",
        "Ile wynosi główna stopa procentowa Narodowego Banku Polskiego?",
    ),
    "real_interest_rate": (
        "What is left of the main interest rate after the rise of prices?",
        "Ile zostaje z głównej stopy procentowej po odjęciu wzrostu cen?",
    ),
    "gg_debt_gdp": (
        "How large is the public debt compared with what the economy produces in a year?",
        "Jak duży jest dług publiczny w porównaniu z tym, co gospodarka wytwarza w ciągu roku?",
    ),
    "gg_balance_gdp": (
        "By how much do public revenues exceed or miss public spending, compared with GDP?",
        "O ile dochody publiczne są większe lub mniejsze od wydatków, w porównaniu z PKB?",
    ),
    "industrial_production": (
        "By how much did the output of industry change in a year, without the effect of prices?",
        "O ile zmieniła się w ciągu roku produkcja przemysłu, bez wpływu cen?",
    ),
    "construction_output": (
        "By how much did the output of construction change in a year, without the effect of prices?",
        "O ile zmieniła się w ciągu roku produkcja budownictwa, bez wpływu cen?",
    ),
    "retail_sales": (
        "By how much did shops sell more or less than a year before, without the effect of prices?",
        "O ile więcej lub mniej sprzedały sklepy niż rok wcześniej, bez wpływu cen?",
    ),
    "business_climate": (
        "Do more firms in industry see their situation as good or as bad?",
        "Czy więcej firm przemysłowych ocenia swoją sytuację jako dobrą, czy jako złą?",
    ),
    "total_fertility_rate": (
        "How many children would a woman have if births stayed as they are this year?",
        "Ile dzieci urodziłaby kobieta, gdyby urodzenia pozostały takie jak w tym roku?",
    ),
    "life_expectancy": (
        "How many years would a newborn live if mortality stayed as it is this year?",
        "Ile lat przeżyłby noworodek, gdyby umieralność pozostała taka jak w tym roku?",
    ),
}


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.kpi_rules.complete")


def rows(*keys: str) -> str:
    """A list of questions for these KPIs."""
    return "\n".join(["kpi_key,question_en,question_pl", *(f'{key},"What, so?",Co?' for key in keys)]) + "\n"


def folder(*kpis: dict[str, str], questions: str | None = None, measures: Any = None) -> Path:
    """The lists with these KPIs, each with a series of its own when none are given."""
    own = [series(row["kpi_key"], f"gus:{row['kpi_key']}:pct") for row in kpis]
    text = rows(*(row["kpi_key"] for row in kpis)) if questions is None else questions
    return lists({"kpi": list(kpis), "kpi_measure": own if measures is None else measures}, {FILE: text})


def draft(key: str, root: Path) -> str:
    """What the KPI lacks."""
    return f"draft: {', '.join(module().drafts(root).get(key, ['nothing']))}"


def asked() -> dict[str, tuple[str, str]]:
    """The questions of the repository for the KPIs named above."""
    with (ROOT / FILE).open(encoding="utf-8", newline="") as file:
        found = {row["kpi_key"]: (row["question_en"], row["question_pl"]) for row in csv.DictReader(file)}
    return {key: found.get(key, ("", "")) for key in QUESTIONS}


def refused(root: Path) -> str:
    """What the check of a pull request says."""
    return "refused: " + "; ".join(module().check_pull_request(root))


def main() -> int:
    """All scenarios of KPI-002."""
    cases = Cases()
    cases.same(
        "S-KPI-002-1",
        "gdp_per_capita without definition_pl",
        found=lambda: draft("gdp_per_capita", folder(kpi("gdp_per_capita", definition_pl=" "))),
        expected="draft: definition_pl",
    )
    cases.same(
        "S-KPI-002-1",
        "every part, one by one",
        found=lambda: module().drafts(
            folder(
                kpi("a", definition_en=""),
                kpi("b", unit_key="no_such_unit"),
                kpi("c", frequency_default="X"),
                kpi("d", subgroup_key="economy"),
                kpi("e", subgroup_key="economy.no_such"),
                kpi("f"),
                kpi("g"),
                measures=[series(key, f"gus:{key}:pct") for key in "abcdeg"],
            )
        ),
        expected={
            "a": ["definition_en"],
            "b": ["unit"],
            "c": ["frequency"],
            "d": ["subject"],
            "e": ["subject"],
            "f": ["series"],
        },
    )
    cases.same(
        "S-KPI-002-1",
        "a KPI that lacks everything, in the order of the parts",
        found=lambda: module().missing(
            "a",
            folder(
                {name: "a" if name == "kpi_key" else "" for name in kpi("a")},
                questions=rows("b"),
                measures=[series("b", "x:y")],
            ),
        ),
        expected=list(module_parts()),
    )

    def unknown() -> str:
        try:
            return str(module().missing("no_such", folder(kpi("a"))))
        except LookupError as error:
            return str(error).strip("'\"")

    cases.same("S-KPI-002-1", "a KPI that is not in the list", found=unknown, expected="no KPI no_such")
    cases.same(
        "S-KPI-002-2",
        "no question",
        found=lambda: draft("a", folder(kpi("a"), questions=rows())),
        expected="draft: question",
    )
    cases.same(
        "S-KPI-002-2",
        "a question in one language, one that asks nothing, and a good one",
        found=lambda: module().drafts(
            folder(kpi("a"), kpi("b"), kpi("c"), questions=rows("c") + "a,What?,\nb,What.,Co?\n")
        ),
        expected={"a": ["question"], "b": ["question"]},
    )
    for key in ("unemployment_rate", "registered_unemployment_rate"):
        cases.same("S-KPI-002-3", key, found=lambda key=key: asked()[key], expected=QUESTIONS[key])
    cases.same("S-KPI-002-3", "all questions of the list above", found=asked, expected=QUESTIONS)
    twins = [series("a", "gus:x:pct"), series("a", "gus:y:pct"), series("b", "gus:y:pct"), series("b", "gus:x:pct")]
    cases.same(
        "S-KPI-002-4",
        "a and b",
        found=lambda: refused(folder(kpi("b"), kpi("a"), measures=twins)).replace("a and b: ", ""),
        expected="refused: same meaning",
    )
    cases.same(
        "S-KPI-002-4",
        "both are named; another unit or one more series is another meaning",
        found=lambda: module().check_pull_request(
            folder(
                kpi("b"),
                kpi("a"),
                kpi("c", unit_key="per_100"),
                kpi("d"),
                kpi("e"),
                kpi("f"),
                measures=[
                    *twins,
                    series("c", "gus:x:pct"),
                    series("c", "gus:y:pct"),
                    series("d", "gus:x:pct"),
                ],
            )
        ),
        expected=["a and b: same meaning"],
    )
    cases.same(
        "S-KPI-002-4",
        "a published KPI that lacks a part; a draft is no fault",
        found=lambda: module().check_pull_request(
            folder(kpi("a", status="published", definition_pl="", unit_key=""), kpi("b", definition_pl=""))
        ),
        expected=["a: definition_pl", "a: unit"],
    )
    cases.same(
        "S-KPI-002-4",
        "without a folder the lists of the repository are read",
        found=lambda: [module().missing("gdp_volume_growth"), "gdp_volume_growth" in module().drafts()],
        expected=[[], False],
    )
    cases.same("S-KPI-002-4", "the lists of today", found=lambda: module().check_pull_request(ROOT), expected=[])
    return cases.end()


def module_parts() -> tuple[str, ...]:
    """The agreed names of the parts."""
    return ("definition_pl", "definition_en", "unit", "frequency", "subject", "series", "question")


if __name__ == "__main__":
    raise SystemExit(main())
