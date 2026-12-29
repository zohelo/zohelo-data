"""Scenario check of STORE-020: original files get a second copy in Google Drive.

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
from ops.proof.worlds.storage_second_copy import cut_off, five_hours, no_key, world

PROVES = ["ops/cost/second_copy.py"]


def main() -> int:
    """All scenarios of STORE-020."""
    cases = Cases()
    five = "S-STORE-020-5"
    six = "S-STORE-020-6"
    new = "pack-20270102T081000Z-1.tar"
    cases.same(
        five, "1 pack without index", found=lambda: world(cut_off), expected=f"{new}, {new}.json, 6 entries, 0 missing"
    )
    late = "0, 1 pack, something left True; then 0 missing, no alert"
    cases.same(five, "5 hours are over", found=lambda: world(five_hours), expected=late)
    asks = "0, second-copy:key (the owner), 0 files; then no alert, 0 missing"
    empty = dict.fromkeys(SETTINGS, "")
    cases.same(six, "no key yet", found=lambda: world(no_key(), settings=empty), expected=asks)
    cases.same(six, "the right was taken back", found=lambda: world(no_key("invalid_grant")), expected=asks)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
