"""Scenario check of SRC-019: the register says that four sources wait for a permission.

Written by the architect before the change. The finished files wait in .assembly/proof/ingestion/register/. Each has two
lines more after its status: "waits_for: permission" and "since: <day>", as SRC-003 reads them.
"""

from __future__ import annotations

from ops.proof.waits import prove

PROVES = ["ingestion/register/*"]
WAITING = {
    "GL-035": "2026-12-22",
    "GL-040": "2026-11-30",
    "CD-033": "2026-11-30",
    "PL-ENV-016": "2026-11-30",
}


def main() -> int:
    """The scenario of SRC-019."""
    return prove("SRC-019", WAITING, "4 sources", "4 wait for permission")


if __name__ == "__main__":
    raise SystemExit(main())
