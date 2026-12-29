"""Scenario check of STORE-008: original files get a second copy in Google Drive.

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
from ops.proof.worlds.storage_second_copy import FIRST, counted, first_and_second, order, world

PROVES = ["ops/cost/second_copy.py"]


def main() -> int:
    """All scenarios of STORE-008."""
    cases = Cases()
    one = "S-STORE-008-1"
    runs = f"[0, 0], {FIRST}, {FIRST}.json, 6 entries, 1 zst, 0 wrong, no alert; then 0 files, test as before"
    cases.same(one, "3 files and 3 receipts, two runs", found=lambda: world(first_and_second), expected=runs)
    right = "in order True, the tar file holds the same names and sizes True, 0 wrong"
    cases.same(one, "the pack", found=lambda: world(order), expected=right)
    state = "3 files, 3 receipts, 0 missing, bytes True, unknown named True, 2027-01-02T07:10Z, fields all"
    cases.same(one, "the state", found=lambda: world(counted), expected=state)
    dict.fromkeys(SETTINGS, "")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
