"""Scenario check of SRC-020: the register says that four Polish sources wait for a permission.

Written by the architect before the change. The finished files wait in .assembly/proof/ingestion/register/. Each has two
lines more after its status: "waits_for: permission" and "since: <day>", as SRC-003 reads them.
"""

from __future__ import annotations

from ops.proof.waits import prove

PROVES = ["ingestion/register/*"]
WAITING = {
    "PL-ENV-027": "2026-11-12",
    "PLG-013": "2026-11-30",
    "PLG-025": "2026-12-01",
    "TP-007": "2026-11-30",
}


def main() -> int:
    """The scenario of SRC-020."""
    return prove("SRC-020", WAITING, "4 sources", "4 wait for permission")


if __name__ == "__main__":
    raise SystemExit(main())
