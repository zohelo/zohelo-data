"""Scenario check of STORE-018: original files get a second copy in Google Drive.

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
from ops.proof.worlds.storage_second_copy import FIRST, large, moved, never_deletes, several, world

PROVES = ["ops/cost/second_copy.py"]


def main() -> int:
    """All scenarios of STORE-018."""
    cases = Cases()
    one = "S-STORE-018-1"
    two = "S-STORE-018-2"
    alone = f"file-<sha256>, file-<sha256>.json, {FIRST}, {FIRST}.json, right True; then 0 files"
    cases.same(one, "a file larger than a pack", found=lambda: world(large), expected=alone)
    packs = "3 packs, numbers True, at most the limit, 14 entries"
    cases.same(one, "more than one pack", found=lambda: world(several), expected=packs)
    cases.same(
        one, "nothing is deleted", found=lambda: world(never_deletes), expected="0 files gone, 0 deletions asked"
    )
    again = "0 files sent; same content in b: [None]"
    cases.same(two, "moved to the Archive", found=lambda: world(moved), expected=again)
    dict.fromkeys(SETTINGS, "")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
