"""The second copy of the original files in Google Drive (STORE-008): `python -m ops.cost.second_copy copy`.

What lies in the folder of the second copy:

    pack-20270102T071000Z-1.tar         a tar file without compression, the first of the run that began at this time
    pack-20270102T071000Z-1.tar.json    its index: a JSON list with one entry for each file or receipt in it
    file-<sha256>                       one stored file of more than PACK bytes, as it is
    file-<sha256>.json                  its index, with one entry

An entry: {"key", "source", "sha256" (null for a receipt), "zst" (true or false), "start", "size"}. key is the place in
01_landing, also for a file that is read from the Archive. start and size are the place of the stored bytes in the pack:
pack[start : start + size]. The names in the tar file are the keys."""

from datetime import datetime

PACK = 1000**3  # bytes of a pack at most, with everything that belongs to the tar file
COPY_LIMIT = 400 * 1000**3  # bytes of all files in the folder at most
KEEP_FREE = 500 * 1000**3  # bytes of the plan that stay free for the owner
HOURS = 5
WORKERS = 16
STATE = "_control/state/second_copy.json"  # in the storage STORAGE_LAKEHOUSE_BUCKET_NAME


def now() -> datetime:
    """The time, in UTC. The program asks it here: at the start, before each pack and at the end."""


def main(arguments: list[str] | None = None) -> int:
    """Sends what is missing: source by source, in each its files by SHA-256 and then its receipts by key. 0, also when
    a limit or a missing right stopped it, because then the owner has an alert.

    STATE afterwards: {"start", "end" ("YYYY-MM-DDTHH:MMZ"), "files", "receipts" (entries in all indexes now), "bytes"
    (of all files of the folder), "missing" (files and receipts that no index names yet), "unknown" (a list of texts:
    the fault of each source for which landing_objects raised RuntimeError; the other sources are copied), "test" (as it
    was; left out when there was none)}."""
