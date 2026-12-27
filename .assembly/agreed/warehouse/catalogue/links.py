"""What is made from what (CAT-002)."""

from pathlib import Path


def links(root: Path) -> list[tuple[str, str]]:
    """(from, to) of every step between two names, read from the program files under root alone.

    Names: "source:<source_system>", "bronze.<table>", "silver.<table>", "gold_stage.<table>", "gold.<table>",
    "kpi:<kpi>", "file:<path below 06_published>"."""


def before(name: str, steps: list[tuple[str, str]]) -> list[str]:
    """Everything it is made from, the nearest first; empty when there is nothing."""


def after(name: str, steps: list[tuple[str, str]]) -> list[str]:
    """Everything made from it, the nearest first. The view says "used by nothing" when it is empty."""


def main() -> int:
    """Writes the steps to meta.catalogue_link."""
