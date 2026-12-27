"""The number of decimals of a KPI (KPI-005)."""


def of_values(values: list[str]) -> int:
    """The largest number of decimals among the values as the publisher wrote them ("5.0" has 1)."""


def of_unit(unit: str) -> int:
    """The number of warehouse/seed_rows/unit_decimals for the unit."""


def decimals(values: list[str], unit: str, calculated: bool) -> int:
    """of_unit for a KPI that we calculate, else of_values."""
