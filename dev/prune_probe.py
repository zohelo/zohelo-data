"""Read-only probe (#3520): time each read of archive.prune for one source; dump stacks if it stalls.

archive_policy of gddkia_gpr is prune: report, so retention.main writes nothing.
"""
import faulthandler
import sys
import time

from ingestion.common import r2, retention
from ingestion.common.report import annotate

source = sys.argv[1] if len(sys.argv) > 1 else "gddkia_gpr"
faulthandler.dump_traceback_later(240, repeat=True)

timings = {}
client, bucket = r2.s3(), r2.req("STORAGE_LANDING_BUCKET_NAME")
for name, fn in [
    ("landing_objects", lambda: r2.landing_objects(client, bucket, source)),
    ("archived", lambda: r2.archived(client, bucket, source)),
    ("old_receipts", lambda: retention.old_receipts(client, bucket, source)),
    ("bronze_hashes", lambda: retention.bronze_hashes(source)),
]:
    t = time.monotonic()
    out = fn()
    timings[name] = {"s": round(time.monotonic() - t, 1), "n": len(out)}
    print(name, timings[name], flush=True)
annotate("notice", f"{source} prune probe reads", timings)
t = time.monotonic()
rc = retention.main(["--source", source])
annotate("notice", f"{source} prune probe main", {"rc": rc, "s": round(time.monotonic() - t, 1)})
faulthandler.cancel_dump_traceback_later()
