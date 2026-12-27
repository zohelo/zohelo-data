"""Made-up answers of the Sejm API in the shape of the published ones, for the checks about members and votes.

    pages = parliament(members={9: 1, 10: 1}, votes={(10, 58): 60})
    with Files() as files, Publisher(pages) as publisher: ...

The fields are those the API sent on 27 Dec 2026; term 9 has no e-mail. No person is real.
"""

from __future__ import annotations

from collections import Counter
import json
from typing import Any

from ops.proof.publisher import Answers, answer

BASE = "https://api.sejm.gov.pl"
WORDS = ("YES", "NO", "ABSTAIN", "NO_VOTE", "ABSENT")


def member(term: int, number: int, **other: Any) -> dict[str, Any]:
    """One entry of the list of members."""
    first, last = f"Anna{number}", f"Próba{number}"
    entry = {
        "id": number,
        "firstName": first,
        "lastName": last,
        "secondName": "Maria",
        "firstLastName": f"{first} {last}",
        "lastFirstName": f"{last} {first}",
        "accusativeName": f"{first} {last}",
        "genitiveName": f"{first} {last}",
        "active": True,
        "club": "KLUB",
        "districtNum": 7,
        "districtName": "Chełm",
        "voivodeship": "lubelskie",
        "birthDate": "1970-01-01",
        "birthLocation": "Płock",
        "educationLevel": "wyższe",
        "profession": "lekarz",
        "numberOfVotes": 12345,
        "oathDate": "2023-11-13",
    }
    return entry | ({"email": "anna@example.org"} if term == 10 else {}) | other


def voting(term: int, sitting: int, number: int, words: list[str]) -> dict[str, Any]:
    """The answer about one vote with the mark of each member."""
    counted, by_list = Counter(words), "VOTE_VALID" in words
    entry = {
        "term": term,
        "sitting": sitting,
        "sittingDay": 1,
        "votingNumber": number,
        "date": f"2026-12-{1 + number % 28:02d}T10:00:00",
        "title": "Głosowanie próbne",
        "topic": "całość",
        "kind": "ON_LIST" if by_list else "ELECTRONIC",
        "yes": counted["YES"],
        "no": counted["NO"],
        "abstain": counted["ABSTAIN"],
        "notParticipating": counted["ABSENT"],
        "totalVoted": len(words) - counted["ABSENT"] - counted["NO_VOTE"],
        "votes": [
            {
                "MP": n,
                "club": "KLUB",
                "firstName": f"Anna{n}",
                "lastName": f"Próba{n}",
                "secondName": "Maria",
                "vote": w,
            }
            for n, w in enumerate(words, 1)
        ],
    }
    if by_list:
        for one in entry["votes"]:
            one["listVotes"] = {"1": "YES", "2": "NO"} if one["vote"] == "VOTE_VALID" else {}
    return entry


def marks(members: int) -> list[str]:
    """So many marks, every word in turn."""
    return [WORDS[n % len(WORDS)] for n in range(members)]


def parliament(
    members: dict[int, int] | None = None,
    votes: dict[tuple[int, int], int] | None = None,
    lists: set[tuple[int, int, int]] | None = None,
) -> dict[str, Answers]:
    """The server: `members` per term, `votes` per (term, sitting), and those of them that are votes on a list."""
    votes, pages = votes or {}, {f"{BASE}/robots.txt": [answer(200, "User-agent: *\nAllow: /\n")]}
    pages[f"{BASE}/sejm/term"] = [_json([{"num": 9, "current": False}, {"num": 10, "current": True}])]
    for term in (9, 10):
        root = f"{BASE}/sejm/term{term}"
        sittings = {sitting: number for (of, sitting), number in votes.items() if of == term}
        days = [{"proceeding": s, "date": "2026-12-01", "votingsNum": n} for s, n in sorted(sittings.items())]
        pages[f"{root}/MP"] = [_json([member(term, n) for n in range(1, 1 + (members or {}).get(term, 1))])]
        pages[f"{root}/votings"] = [_json(days)]
        pages[f"{root}/proceedings"] = [_json([])]
        pages[f"{root}/prints"] = [_json([])]
        for sitting, number in sittings.items():
            found = []
            for n in range(1, number + 1):
                words = ["VOTE_VALID", "ABSENT"] if (term, sitting, n) in (lists or set()) else marks(5)
                entry = voting(term, sitting, n, words)
                pages[f"{root}/votings/{sitting}/{n}"] = [_json(entry)]
                found.append({key: value for key, value in entry.items() if key != "votes"})
            pages[f"{root}/votings/{sitting}"] = [_json(found)]
    return pages


def _json(value: Any) -> Any:
    return answer(200, json.dumps(value, ensure_ascii=False))
