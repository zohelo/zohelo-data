"""Read-only probe of the robots-allowed HTML pages of www.senat.gov.pl (#3241, owner route of 30 Nov 22:21Z).

Test branch only. Uses the source's own polite client (robots.txt first, one request at a time, 1.1 s pause, the
platform's user agent, stop without retry on 401/403/429 or a bot page). At most six GETs: robots.txt, the sittings
list, one sitting-day votes page, one vote print page, the senators list and the clubs list. Prints key names and
counts only (layout markers, parsed field names, row counts, class names); no names and no values. Writes nothing.
"""

from __future__ import annotations

from collections import Counter
import re
import sys

from ingestion.common.report import annotate
from ingestion.to_landing.senat import Client, Stop, pages

CLUBS = "/sklad/kluby-i-kola/"


def classes(fragment: str, n: int = 25) -> dict:
    found = Counter()
    for value in re.findall(r'class="([^"]+)"', fragment):
        found[value.strip()] += 1
    return dict(found.most_common(n))


def hrefs(fragment: str, n: int = 20) -> dict:
    """Internal link shapes with digits and slugs masked."""
    found = Counter()
    for href in re.findall(r'href="(/[^"#?]*)"', fragment):
        shape = re.sub(r"\d+", "N", href)
        shape = re.sub(r",[a-z0-9-]{3,}\.html$", ",SLUG.html", shape)
        found[shape] += 1
    return dict(found.most_common(n))


def main() -> int:
    web = Client(max_requests=8, minutes=10)
    out: dict = {}
    try:
        web.read_robots()
        out["robots"] = {"gfx_allowed": web.robots.can_fetch("x", "https://www.senat.gov.pl/gfx/x"), "clubs_allowed":
                         web.robots.can_fetch("x", "https://www.senat.gov.pl" + CLUBS)}  # fmt: skip
        r = web.get("/prace/posiedzenia/", "sittings")
        listed = pages.sittings(r.content)
        rows = listed["sittings"]
        out["sittings_page_1"] = {"bytes": len(r.content), "last_page": listed["last_page"], "sittings": len(rows),
                                  "with_days": sum(1 for s in rows if s["day_numbers"]),
                                  "statuses": dict(Counter(s["status_text"] for s in rows)),
                                  "keys": sorted(rows[0]) if rows else []}  # fmt: skip
        annotate("notice", "senat html probe: robots + sittings", out)
        sitting = next(s for s in rows if s["day_numbers"] and s["status_text"] == "Zakończone")
        day = sitting["day_numbers"].split("|")[0]
        r = web.get(f"/prace/posiedzenia/przebieg,{sitting['sitting_id']},{day},glosowania.html", "day")
        parsed = pages.day_votes(r.content, sitting["sitting_id"], day)
        page = pages.decoded(r.content)
        out_day = {"bytes": len(r.content), "votes": len(parsed["votes"]), "keys": sorted(parsed),
                   "senator_links": len(re.findall(r"/sklad/senatorowie/senator,", page)),
                   "club_words": len(re.findall(r"klub", page, re.I)),
                   "classes": classes(page.split('<div class="meeting-title">', 1)[-1])}  # fmt: skip
        annotate("notice", "senat html probe: day page", out_day)
        vote_id = parsed["votes"][0]["vote_id"]
        r = web.get(f"/prace/posiedzenia/glosowanie-drukuj,{vote_id}.html", "vote")
        result = pages.vote_result(r.content)
        page = pages.decoded(r.content)
        box = page.split('<div class="ajax-szczegoly-glosowania">', 1)[1].split("<footer", 1)[0]
        first = box.split('<div class="senator">', 2)
        out_vote = {"bytes": len(r.content), "keys": sorted(result), "senators_listed": result["senators_listed"],
                    "marks": result["mark_counts"], "totals_add_up": int(result["votes_for"]) + int(
                        result["votes_against"]) + int(result["abstained"]) == int(result["voted"]),
                    "senator_row_classes": classes(first[1]) if len(first) > 1 else {},
                    "senator_links": len(re.findall(r"/sklad/senatorowie/senator,", box)),
                    "club_words": len(re.findall(r"klub", box, re.I)),
                    "box_classes": classes(box, 30)}  # fmt: skip
        annotate("notice", "senat html probe: vote print page", out_vote)
        r = web.get("/sklad/senatorowie/", "senators")
        listed = pages.senators(r.content)
        annotate("notice", "senat html probe: senators", {"bytes": len(r.content), "senators": len(listed),
                 "with_annotation": sum(1 for s in listed if s["annotation"]), "keys": sorted(listed[0]),
                 "club_words": len(re.findall(r"klub", pages.decoded(r.content), re.I))})  # fmt: skip
        r = web.get(CLUBS, "clubs")
        if r is None:
            annotate("warning", "senat html probe: clubs", {"status": 404})
        else:
            page = pages.decoded(r.content)
            main_part = page.split("<main", 1)[-1].split("<footer", 1)[0]
            annotate("notice", "senat html probe: clubs", {"bytes": len(r.content), "final_path": r.url[24:80],
                     "h2": len(re.findall(r"<h2", main_part)), "h3": len(re.findall(r"<h3", main_part)),
                     "senator_links": len(re.findall(r"/sklad/senatorowie/senator,", main_part)),
                     "classes": classes(main_part, 30), "hrefs": hrefs(main_part)})  # fmt: skip
    except Stop as exc:
        annotate("error", "senat html probe stopped", {"stopped": str(exc)[:400], "requests": web.made})
        return 1
    except (ValueError, StopIteration, IndexError) as exc:
        annotate("error", "senat html probe: layout", {"error": f"{type(exc).__name__}: {str(exc)[:300]}",
                 "requests": web.made})  # fmt: skip
        return 1
    annotate("notice", "senat html probe done", {"requests": web.made})
    return 0


if __name__ == "__main__":
    sys.exit(main())
