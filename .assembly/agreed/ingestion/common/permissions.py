"""The permissions that are still to be asked for, as one list (SRC-007). It only reads: nothing is sent from here."""

from pathlib import Path
from typing import Any


def lines(root: Path) -> list[dict[str, Any]]:
    """The entries of permissions.yaml in their order, each with "sources" (the names of its register entries: the
    source_system, else the id), "publisher" (the "provider" of the
    register, each once, joined by ", "), "use", "question", "page", "asked" ("not asked yet" or
    the day, "2027-01-05") and "answer" ("" when there is none)."""


def check_pull_request(root: Path) -> list[str]:
    """One text per fault, <source> as in lines():
    "<source> waits for a permission and is not on the list"      "waits_for: permission" in the register (SRC-003)
    "<source>: no question", "no use", "no page"                  empty, or a page that does not begin with https://
    "<source>: an answer without the day it was asked"
    "<id>: not in the register"
    "<source>: write the answer into the list of terms"    an answer that does not begin with "no" or "No", while the
        source has no row in warehouse/seed_rows/source or its licence_key there is "unresolved" """


def main() -> int:
    """Prints the list as a table and adds it to the summary of the run."""
