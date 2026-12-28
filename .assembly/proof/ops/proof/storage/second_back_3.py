"""Scenario check of STORE-022: the second copy is read back.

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
from ops.proof.worlds.storage_second_back import alone, back, one_missing, shared, unknown, without_receipt

PROVES = ["ops/cost/second_back.py"]


def main() -> int:
    """All scenarios of STORE-022."""
    cases = Cases()
    four = "S-STORE-022-4"
    five = "S-STORE-022-5"
    all_ = "0, 2 files, 2 receipts, right names and bytes True"
    cases.same(four, "a source with 2 files", found=lambda: alone(back), expected=all_)
    b = "0, 1 files, 1 receipts, under the key of b True"
    cases.same(four, "the same bytes in two sources", found=lambda: alone(shared), expected=b)
    cases.same(four, "no receipt", found=lambda: alone(without_receipt), expected="0, 1 files, 0 receipts, one")
    cases.same(four, "one content is missing", found=lambda: alone(one_missing), expected="True, 1, one")
    none = "1, no files of nothing in the second copy"
    cases.same(five, "a source that is not there", found=lambda: alone(unknown), expected=none)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
