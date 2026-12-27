"""Refused files that are still open (LOAD-002)."""

FILE = "_control/state/refused/{source}.json"
# {"source": "nbp", "state": "late", "reason": "newest file refused",
#  "files": [{"item": "rates_archive", "file": "01_landing/nbp/a.json", "reason": "column added: comment",
#             "date": "2026-12-27"}]}
# Without an open file "state" is "good", "reason" is "" and "files" is empty.
