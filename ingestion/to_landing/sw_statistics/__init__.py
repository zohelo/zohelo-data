"""Prison Service statistics: Landing activities (register PLG-032, sw.gov.pl).

The Central Board of the Prison Service lists its statistics on one page, LISTING: every monthly workbook
("Informacja statystyczna", tables 1-42) is a link to an .xlsx file whose text is the report month
("październik 2026 r.", "wrzesień 2020r."), from September 2020; a corrected workbook of a month is a second link
"<month> <year> r. korekta tabl. <n>" and holds the whole workbook again (Dev probe 46468688690: every table
present). The file addresses are not identifiers (hash names under migrated-assets, dated folders with "_0"
suffixes), so entity = the report month (YYYY-MM) read from the link text, and a month's file = its correction when
there is one, else its workbook; two corrections of one month, or a link text with a month name in another shape,
fail Landing instead of being guessed. Quarterly and annual workbooks on the same page are left out.

Version = the server's Last-Modified. A month whose newest landed copy came from the same address is not downloaded
again; a new address (a correction, a re-upload) is downloaded and lands only when its SHA-256 differs
(bulk_file pattern). Restart unit: one file. One request at a time, PAUSE seconds apart.

TLS: sw.gov.pl sends its leaf certificate without the issuing intermediate (Certum OV TLS G2 R39 CA), so a client
that does not fetch missing intermediates (Python, unlike browsers) cannot build the chain (Dev probe 46467843365:
"unable to verify the first certificate"). INTERMEDIATE is that certificate as Certum publishes it at the address
named in the leaf's Authority Information Access field
(http://certumovtlsg2r39ca.repository.certum.pl/certumovtlsg2r39ca.cer, SHA-256 fingerprint F5:4C:E2:1E:...:9C:4C,
valid to 2039-06-05), issued by Certum Trusted Root CA of certifi's bundle (openssl verify: OK). Requests verify the
chain and host name as usual against certifi's roots plus this one certificate; verification is never switched off.

landing.inspect  months listed vs Landing (current / new address / missing); no writes
landing.extract  every month not landed from its current address, oldest first, one download at a time
landing.verify   every receipt has its file (bulk_file pattern)
"""

from __future__ import annotations

from collections.abc import Iterator
import contextlib
import os
import re
import tempfile
import time
from typing import Any

SOURCE = "sw_statistics"
LISTING = "https://sw.gov.pl/strona/Statystyka"
PAUSE = 3.0
MONTHS = {
    "styczeń": 1, "luty": 2, "marzec": 3, "kwiecień": 4, "maj": 5, "czerwiec": 6,
    "lipiec": 7, "sierpień": 8, "wrzesień": 9, "październik": 10, "listopad": 11, "grudzień": 12,
}  # fmt: skip
# "<month> <year> r." or "<month> <year>r.", optionally followed by " korekta ..." (the correction workbook)
MONTHLY = re.compile(r"^(?P<month>[a-ząćęłńóśźż]+) (?P<year>20[0-9]{2}) ?r\.(?P<rest>.*)$")
INTERMEDIATE = """-----BEGIN CERTIFICATE-----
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
el23wRxXFIL7DPC9VE11xA==
-----END CERTIFICATE-----
"""


@contextlib.contextmanager
def site_tls() -> Iterator[str]:
    """certifi's roots plus INTERMEDIATE as the CA bundle of requests (REQUESTS_CA_BUNDLE) for the block's calls."""
    import certifi

    with tempfile.TemporaryDirectory(prefix="zohelo-sw-") as folder:
        bundle = os.path.join(folder, "ca.pem")
        with open(certifi.where(), encoding="ascii") as roots, open(bundle, "w", encoding="ascii") as out:
            out.write(roots.read() + "\n" + INTERMEDIATE)
        before = os.environ.get("REQUESTS_CA_BUNDLE")
        os.environ["REQUESTS_CA_BUNDLE"] = bundle
        try:
            yield bundle
        finally:
            if before is None:
                os.environ.pop("REQUESTS_CA_BUNDLE", None)
            else:
                os.environ["REQUESTS_CA_BUNDLE"] = before


def match(links: list[tuple[str, str]]) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Specs of the monthly workbooks (entity YYYY-MM -> the correction's address if any, else the workbook's) and
    the problems: link texts that name a month in another shape, and months with several workbooks or corrections."""
    workbooks = [(href, " ".join(text.split())) for href, text in links if re.search(r"\.xlsx$", href, re.IGNORECASE)]
    found: dict[str, dict[str, list[str]]] = {}
    odd = []
    for href, text in dict.fromkeys(workbooks):
        m = MONTHLY.match(text.lower())
        if not m or m.group("month") not in MONTHS:
            if any(text.lower().startswith(name) for name in MONTHS):
                odd.append(text)
            continue
        rest = m.group("rest").strip()
        if rest and not rest.startswith("korekta"):
            odd.append(text)
            continue
        entity = f"{m.group('year')}-{MONTHS[m.group('month')]:02d}"
        found.setdefault(entity, {"main": [], "korekta": []})["korekta" if rest else "main"].append(href)
    specs, several = {}, {}
    for entity, kinds in sorted(found.items()):
        if len(kinds["main"]) > 1 or len(kinds["korekta"]) > 1 or not kinds["main"]:
            several[entity] = {k: len(v) for k, v in kinds.items()}
            continue
        url = (kinds["korekta"] or kinds["main"])[0]
        specs[entity] = {"entity": entity, "url": url, "format": "raw", "corrected": bool(kinds["korekta"])}
    return specs, {"odd_link_texts": odd, "months_not_once": several}


def discover() -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    from ingestion.common.gus_publications import _links

    links = _links(LISTING)
    specs, problems = match(links)
    months = sorted(specs)
    summary: dict[str, Any] = {
        "monthly_workbooks": len(specs),
        "first": months[0] if months else None,
        "last": months[-1] if months else None,
        "corrected": sorted(e for e, s in specs.items() if s["corrected"]),
        "gaps": gaps(months),
        **problems,
    }
    return specs, summary


def gaps(months: list[str]) -> list[str]:
    """Months missing between the first and the last listed month (reported, not an error: the page decides)."""
    if not months:
        return []
    y, m = map(int, months[0].split("-"))
    out, listed = [], set(months)
    while f"{y}-{m:02d}" < months[-1]:
        if f"{y}-{m:02d}" not in listed:
            out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def held(landing_root: str = "01_landing") -> dict[str, dict[str, Any]]:
    """The newest landed receipt of every month."""
    from ingestion.common.r2 import req, s3
    from ingestion.to_landing.patterns import bulk_file

    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    newest: dict[str, dict[str, Any]] = {}
    for receipt in bulk_file.landed(client, bucket, f"{landing_root}/{SOURCE}/snapshot/data/"):
        newest[receipt["entity"]] = receipt  # landed() is oldest first, so the last one wins
    return newest


def _inspect(p) -> int:
    from ingestion.common.report import annotate

    with site_tls():
        specs, summary = discover()
    landed = held()
    summary.update(
        {
            "held": len(landed),
            "missing": sorted(set(specs) - set(landed)),
            "new_address": sorted(e for e, s in specs.items() if e in landed and landed[e]["source_url"] != s["url"]),
        }
    )
    level = "error" if summary["odd_link_texts"] or summary["months_not_once"] or not specs else "notice"
    annotate(level, f"{SOURCE} landing inspect", summary)
    return 1 if level == "error" else 0


def extract(budget_minutes: float, landing_root: str = "01_landing") -> int:
    from ingestion.common.r2 import req, s3
    from ingestion.common.report import annotate
    from ingestion.to_landing.patterns import bulk_file

    deadline = time.monotonic() + budget_minutes * 60
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    landed = held(landing_root)
    results, refused, deferred = [], [], 0
    with site_tls():
        specs, summary = discover()
        todo = [s for e, s in sorted(specs.items()) if e not in landed or landed[e]["source_url"] != s["url"]]
        for n, spec in enumerate(todo):
            if time.monotonic() > deadline:
                deferred = len(todo) - n
                break
            time.sleep(PAUSE)
            try:
                results.append(bulk_file.load_file(client, bucket, SOURCE, spec, landing_root))
            except bulk_file.PermanentError as exc:
                refused.append({"entity": spec["entity"], "error": str(exc)[:120]})
    summary.update(
        {
            "same_address_not_downloaded": len(specs) - len(todo),
            "landed": [r["entity"] for r in results if r["outcome"] != "unchanged"],
            "unchanged": [r["entity"] for r in results if r["outcome"] == "unchanged"],
            "deferred_to_next_run": deferred,
            "refused": refused,
        }
    )
    broken = summary["odd_link_texts"] or summary["months_not_once"] or not specs
    level = "error" if broken or (refused and not results) else "warning" if refused else "notice"
    annotate(level, f"{SOURCE} landing extract", summary)
    return 1 if level == "error" else 0


def _extract(p) -> int:
    return extract(p.budget_minutes)


def _verify(p) -> int:
    from ingestion.to_landing.patterns import bulk_file

    return bulk_file.main(SOURCE, "verify", specs=[{"entity": e} for e in sorted(held())])


ACTIVITIES = {"landing.inspect": _inspect, "landing.extract": _extract, "landing.verify": _verify}
