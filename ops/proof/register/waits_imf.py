"""Scenario check of SRC-017: the register says that three datasets of the IMF wait for a permission.

Written by the architect before the change. The finished files wait in .assembly/proof/ingestion/register/. Each has two
lines more after its status: "waits_for: permission" and "since: <day>", as SRC-003 reads them.
"""

from __future__ import annotations

from ops.proof.waits import prove

PROVES = ["ingestion/register/*"]
WAITING = {
    "GL-012": "2026-11-30",
    "GL-013": "2026-11-30",
    "GL-014": "2026-11-30",
}


def main() -> int:
    """The scenario of SRC-017."""
    return prove("SRC-017", WAITING, "3 sources", "3 wait for permission")


if __name__ == "__main__":
    raise SystemExit(main())
