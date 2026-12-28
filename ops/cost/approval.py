"""The approval code of a clean-up: four signs that name exactly the files or versions it would remove."""

from __future__ import annotations

import hashlib
import json

ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
CODE_LENGTH = 4


def code(names: list[str]) -> str:
    """Four signs (A to Z, 0 to 9) for exactly these names, in any order."""
    digest = hashlib.sha256(json.dumps(sorted(names), separators=(",", ":")).encode("utf-8")).digest()
    number = int.from_bytes(digest[:8], "big")
    return "".join(ALPHABET[(number // len(ALPHABET) ** place) % len(ALPHABET)] for place in range(CODE_LENGTH))


def refused(names: list[str], approved: str) -> str:
    """Empty when approved is the code of these names, else the reason the list is not deleted."""
    if not approved:
        return "not deleted: no approval"
    if approved != code(names):
        return "not deleted: the list is not the approved one"
    return ""


def gate(names: list[str], report: str, approve: str, delete: bool) -> bool:
    """Prints what the list holds unless approve is its code; True when the list is approved."""
    reason = refused(names, approve)
    if not reason:
        return True
    if delete:
        print(reason)
    listed = json.dumps(names, separators=(",", ":"))
    print(f"report: {report}, code to approve {code(names)}")
    print(f"names: {listed}")
    return False
