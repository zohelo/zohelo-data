"""The complete credit line of a value: who published it, the day we took it and what we changed (ACCESS-007)."""

from __future__ import annotations

import datetime
from typing import Any

from ops.access import terms_for as terms_for_module

ENGLISH_MONTHS: tuple[str, ...] = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
CHANGE_EN: dict[str, str] = {
    "converted": "converted by zohelo-data",
    "averaged": "averaged by zohelo-data",
    "calculated": "calculated by zohelo-data",
}
CHANGE_PL: dict[str, str] = {
    "converted": "przeliczono przez zohelo-data",
    "averaged": "uśredniono przez zohelo-data",
    "calculated": "obliczono przez zohelo-data",
}
NOT_RESPONSIBLE_EN: dict[str, str] = {"eurostat": "Eurostat is not responsible for the changed data"}
NOT_RESPONSIBLE_PL: dict[str, str] = {"eurostat": "Eurostat nie odpowiada za zmienione dane"}


def _day_en(taken: str) -> str:
    """The day in English, for example "5 Jan 2027"."""
    day = datetime.date.fromisoformat(taken)
    return f"{day.day} {ENGLISH_MONTHS[day.month - 1]} {day.year}"


def _day_pl(taken: str) -> str:
    """The day in Polish form, for example "23.12.2026"."""
    day = datetime.date.fromisoformat(taken)
    return f"{day.day:02d}.{day.month:02d}.{day.year}"


def _terms(source: str, dataset: str, area: str) -> dict[str, Any]:
    """The settled terms of the source for this dataset and area; a fault when they are not settled."""
    found = terms_for_module.terms_for(source, dataset, area)
    if found is None:
        raise ValueError(f"the terms of {source} are not settled")
    return found


def credit(source: str, taken: str, changed: str = "", dataset: str = "", area: str = "") -> dict[str, str]:
    """{"pl": ..., "en": ...} for data taken on the day "YYYY-MM-DD".

    changed: "" or "converted", "averaged", "calculated". Examples: "Source: GUS, downloaded 23 Dec 2026",
    "Źródło: GUS, pobrano 23.12.2026"; a change adds ", converted by zohelo-data" and what the terms ask for."""
    if changed and changed not in CHANGE_EN:
        raise ValueError(f"unknown change: {changed}")
    found = _terms(source, dataset, area)
    en = f"{found['credit_en']}, downloaded {_day_en(taken)}"
    pl = f"{found['credit_pl']}, pobrano {_day_pl(taken)}"
    if not changed:
        return {"pl": pl, "en": en}
    en += f", {CHANGE_EN[changed]}"
    pl += f", {CHANGE_PL[changed]}"
    if source in NOT_RESPONSIBLE_EN:
        en += f". {NOT_RESPONSIBLE_EN[source]}"
        pl += f". {NOT_RESPONSIBLE_PL[source]}"
    return {"pl": pl, "en": en}
