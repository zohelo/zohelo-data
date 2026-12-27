"""From a value in Gold to the original file (FACTS-009). Used by the marks of sudden jumps (QUAL-005)."""


def origin(series: str, area: str, period: str) -> dict[str, str]:
    """{"file", "address", "time", "sha256"} for a value: series is a KPI ("unemployment_rate") or a measure_key, area a
    geography_key ("PL"), period as in the published files ("2026-11", "2026-Q3", "2026"). An unknown value raises
    LookupError."""
