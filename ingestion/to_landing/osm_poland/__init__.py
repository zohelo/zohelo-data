"""OpenStreetMap Poland (CD-027) Landing activities (code in extract.py; route O49: the owner's GitHub release).

landing.inspect   extract.py --mode inspect   the newest osm-poland-* release vs Landing, no download, no writes
landing.extract   extract.py --mode load      each voivodeship extract not landed yet, reduced to tag counts
landing.verify    extract.py --mode verify    every receipt has its data file (Landing or Archive)
"""

from __future__ import annotations


def _extract(mode: str, p) -> int:
    from ingestion.to_landing.osm_poland import extract

    return extract.main(["--mode", mode])


ACTIVITIES = {
    "landing.inspect": lambda p: _extract("inspect", p),
    "landing.extract": lambda p: _extract("load", p),
    "landing.verify": lambda p: _extract("verify", p),
}
