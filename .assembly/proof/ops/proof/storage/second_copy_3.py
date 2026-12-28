"""Scenario check of STORE-019: original files get a second copy in Google Drive.

Written by the architect before the code; the names are those of .assembly/agreed/ops/cost/second_copy.py: copy that
file as it stands and fill in its functions. ops/proof/google_drive.py stands in for Google. Settled here:

- PACK, COPY_LIMIT, KEEP_FREE and HOURS are read when they are used (the check puts smaller ones), never as the default
  value of a parameter.
- The client of the storage is storage_client of ingestion/common/r2_parts/files.py. The sources are the folders below
  01_landing/ (a list with Delimiter "/").
- Before a pack or a large file is sent: when files of the folder + this one > COPY_LIMIT, or free() - this one <
  KEEP_FREE, nothing more is sent and "second-copy:full" is raised. free() == None is no limit.
- A file of more than PACK bytes is read twice: once to work out its SHA-256, and only when this is right once more to
  send it. No file of the storage is written to the disk whole when it is larger than PACK.
- A file whose content is wrong is not sent. The alert "second-copy:content" names the key of each. A pack that
  is left without an entry is not sent.
- The alerts are raised with raise_alert of ops/alerts/cause.py and closed with close_alert. Without a fault of its kind
  each of "second-copy:content", "second-copy:full" and "second-copy:key" is closed at the end of a run. A run that
  could not ask Google closes only what it knows.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.google_drive import SETTINGS
from ops.proof.worlds.storage_second_copy import copy_full, no_space, world, wrong

PROVES = ["ops/cost/second_copy.py"]


def main() -> int:
    """All scenarios of STORE-019."""
    cases = Cases()
    three_ = "S-STORE-019-3"
    four = "S-STORE-019-4"
    told = "second-copy:content, names the file True, only the other one copied True; repaired: no alert, 0 missing"
    for words, size, archive in (("in Landing", 90, ""), ("in the Archive", 90, ".zst"), ("a large file", 120_000, "")):
        cases.same(
            three_,
            f"SHA-256 differs, {words}",
            found=lambda size=size, archive=archive: world(wrong(size, archive)),
            expected=told,
        )
    full = "0, second-copy:full (the owner), 0 files"
    used = 5_000_000_000_000 - 500_000_000_000 - 4_000
    later = f"{full}, 2 missing; then no alert, 0 missing"
    cases.same(four, "500 GB free and a little", found=lambda: world(no_space, usage=used), expected=later)
    cases.same(four, "the copy is almost full", found=lambda: world(copy_full), expected=full)
    dict.fromkeys(SETTINGS, "")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
