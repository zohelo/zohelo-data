"""Scenario check of SRC-018: the register says that WHO, UNICEF, UNODC and IEA wait for a permission.

Written by the architect before the change. The finished files wait in .assembly/proof/ingestion/register/. Each has two
lines more after its status: "waits_for: permission" and "since: <day>", as SRC-003 reads them.
"""

from __future__ import annotations

from ops.proof.waits import prove

PROVES = ["ingestion/register/*"]
WAITING = {
    "GL-024": "2026-11-30",
    "GL-027": "2026-11-30",
    "GL-033": "2026-11-30",
    "GL-034": "2026-11-30",
}


def main() -> int:
    """The scenario of SRC-018."""
    return prove("SRC-018", WAITING, "4 sources", "4 wait for permission")


if __name__ == "__main__":
    raise SystemExit(main())
