"""Scenario check of STORE-009: the second copy is read back.

Written by the architect before the code; the names are those of .assembly/agreed/ops/cost/second_back.py. Settled here:

- PART is read when it is used, never as the default value of a parameter; a file is worked on part after part, also
  when it is unpacked, because one file may have more than 20 GB.
- "test": the alert "second-copy:back" (raise_alert of ops/alerts/cause.py, who "the owner") names the pack in what it
  says failed, and says in to_do to move the pack and its index to the bin. A good answer closes it. When Google refuses
  the key, it prints "Google refuses the key", changes nothing and answers 0: the copy has raised its alert already.
- "back" needs no setting that begins with STORAGE_, no GitHub and no other service than Google Drive. The content of a
  receipt is found by its "sha256" in all indexes; the file is written under "object": {"key"} of the receipt. A file
  that has no receipt is written under the key of its entry.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.storage_second_back import (
    in_turn,
    key_refused,
    monthly,
    nothing_there,
    of_receipt,
    small_parts,
    world,
)

PROVES = ["ops/cost/second_back.py"]


def main() -> int:
    """All scenarios of STORE-009."""
    cases = Cases()
    one = "S-STORE-009-1"
    equal = "0, 1 file read back, equal"
    months = f"{equal}, 2027-03-02, equal True, 3 keys, others kept True, no alert"
    cases.same(one, "three months, 3 files", found=lambda: world(monthly), expected=months)
    turn = (2027 * 12 + 1) % 5
    cases.same(one, "the place of the file in turn", found=lambda: world(in_turn), expected=turn)
    cases.same(one, "a receipt", found=lambda: world(of_receipt(False)), expected=f"{equal}, equal True")
    parts = f"{equal}, at most 1,000 bytes"
    cases.same(one, "read in parts", found=lambda: world(small_parts), expected=parts)
    empty = "0, the second copy is empty, False, no alert"
    cases.same(one, "no copy yet", found=lambda: world(nothing_there), expected=empty)
    refused = "0, Google refuses the key, False, no alert"
    cases.same(one, "the right was taken back", found=lambda: world(key_refused), expected=refused)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
