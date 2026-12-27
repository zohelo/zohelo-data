"""The complete credit line (ACCESS-007)."""


def credit(source: str, taken: str, changed: str = "", dataset: str = "", area: str = "") -> dict[str, str]:
    """{"pl": ..., "en": ...} for data taken on the day "YYYY-MM-DD".

    changed: "" or "converted", "averaged", "calculated". Examples: "Source: GUS, downloaded 23 Dec 2026",
    "Źródło: GUS, pobrano 23.12.2026"; a change adds ", converted by zohelo-data" and what the terms ask for."""
