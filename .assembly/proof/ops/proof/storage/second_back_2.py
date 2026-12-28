"""Scenario check of STORE-021: the second copy is read back.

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
from ops.proof.worlds.storage_second_back import PACK, changed, of_receipt, world

PROVES = ["ops/cost/second_back.py"]


def main() -> int:
    """All scenarios of STORE-021."""
    cases = Cases()
    two = "S-STORE-021-2"
    three_ = "S-STORE-021-3"
    equal = "0, 1 file read back, equal"
    cut = "0, 1 file read back, not equal, equal False"
    cases.same(two, "a receipt that is cut off", found=lambda: world(of_receipt(True)), expected=cut)
    not_equal = "0, 1 file read back, not equal"
    bad = f"{not_equal}, second-copy:back (the owner), names {PACK}, True, equal False; {not_equal}, 1 alert"
    good = f"{equal}, the same key True, no alert"
    cases.same(three_, "1 changed byte, then a new pack", found=lambda: world(changed), expected=f"{bad}; {good}")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
