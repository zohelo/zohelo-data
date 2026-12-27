"""Proves that sources wait for a permission in the register: for the issues that write it into their entries.

from ops.proof.waits import prove

raise SystemExit(prove("SRC-017", {"GL-012": "2026-11-30"}, "1 sources", "1 wait for permission"))
"""

from __future__ import annotations

from collections.abc import Mapping

from ingestion.common import register
from ops.proof.cases import Cases
from ops.proof.store import ROOT


def prove(issue: str, wanted: Mapping[str, str], words: str, result: str) -> int:
    """The case of one issue. wanted: the id of an entry to the day since when it waits."""

    def waiting() -> str:
        found = {str(entry["id"]): entry for entry in register.entries(ROOT)}
        said = {ident: (found[ident].get("waits_for"), str(found[ident].get("since"))) for ident in wanted}
        wrong = [f"{ident}: {said[ident]}" for ident, day in wanted.items() if said[ident] != ("permission", day)]
        return "; ".join(wrong) or f"{len(wanted)} wait for permission"

    cases = Cases()
    cases.same(f"S-{issue}-1", words, found=waiting, expected=result)
    return cases.end()
