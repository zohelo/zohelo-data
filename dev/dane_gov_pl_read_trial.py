"""Dev trial (read-only, no R2 write): the extractor's new sorted-paging read of the dane-gov-pl catalogue, end to end
(catalogue(), the same function extract() lands from), with the facts and the encoded size. Writes nothing.
Deleted before merge.

python -m dev.dane_gov_pl_read_trial
"""

from __future__ import annotations

from hashlib import sha256
import json
import os
import time

from ingestion.to_landing.dane_gov_pl import extract as x


def note(title: str, data, level: str = "notice") -> None:
    message = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::{level} title={title}::{message}", flush=True)
    else:
        print(f"[{level}] {title}: {message}", flush=True)


def main() -> None:
    started = time.monotonic()
    client = x.Client()
    try:
        records, facts = x.catalogue(client, started + 30 * 60)
    except x.Stop as exc:
        note("read failed", {"error": str(exc), "requests": client.requests}, "error")
        return
    body = x.encode(records)
    ids = sorted(records)
    note("read", {**facts, "records": len(records), "requests": client.requests,
                  "mb_read": round(client.bytes / 1e6, 1), "bytes_encoded": len(body),
                  "sha256": sha256(body).hexdigest()[:16], "first_id": ids[0], "last_id": ids[-1],
                  "seconds": round(time.monotonic() - started), **x.newest_modified(records)})
    again = x.Client()
    records2, facts2 = x.catalogue(again, time.monotonic() + 30 * 60)
    note("second read", {**facts2, "same_ids": set(records2) == set(records),
                         "same_bytes": x.encode(records2) == body,
                         "differing_records": sum(1 for k in records if records2.get(k) != records[k])})


if __name__ == "__main__":
    main()
