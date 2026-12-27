"""Made-up answers of the Sejm API about the steps of laws, in the shape of the published ones of 27 Dec 2026.

process(10, 471, act="DU/2024/1248", rcl="RM-0610-43-24", stages=[reading(3, 15, 50, "całość projektu ustawy")])

is the answer of /sejm/term10/processes/471, brief(...) its entry in the list /sejm/term10/processes, and act(...) the
answer of /eli/acts/DU/2024/1248. No text is a real one.
"""

from __future__ import annotations

from typing import Any

KINDS = {"BILL": "projekt ustawy", "DRAFT_RESOLUTION": "projekt uchwały", None: "informacja rządowa"}


def reading(step: int, sitting: int, number: int, about: str, topic: str = "") -> dict[str, Any]:
    """A reading in the Sejm with one vote."""
    vote = {"sitting": sitting, "votingNumber": number, "description": about, "topic": topic, "yes": 231, "no": 200}
    return {
        "date": "2026-12-01",
        "stageName": f"{'I' * step} czytanie na posiedzeniu Sejmu",
        "stageType": "SejmReading",
        "sittingNum": sitting,
        "children": [{"date": "2026-12-01", "stageName": "Głosowanie", "stageType": "Voting", "voting": vote}],
    }


def senate(sitting: int, number: int) -> dict[str, Any]:
    """The later vote about the position of the Senate."""
    return reading(1, sitting, number, "wniosek o odrzucenie uchwały Senatu") | {
        "stageName": "Rozpatrywanie na forum Sejmu stanowiska Senatu",
        "stageType": "SenatePositionConsideration",
    }


def process(
    term: int,
    number: str | int,
    *,
    kind: str | None = "BILL",
    act: str = "",
    rcl: str = "",
    changed: str = "2026-12-01T10:00:00",
    stages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """The full answer about one process."""
    start = {"date": "2026-11-01", "stageName": "Projekt wpłynął do Sejmu", "stageType": "Start"}
    entry = {
        "UE": "NO",
        "changeDate": changed,
        "documentDate": "2026-11-01",
        "documentType": KINDS[kind],
        "links": [],
        "number": str(number),
        "passed": bool(act),
        "processStartDate": "2026-11-01",
        "term": term,
        "title": f"Projekt próbny {number}",
        "stages": [start | {"printNumber": str(number)}, *(stages or [])],
    }
    more = {"documentTypeEnum": kind, "ELI": act, "rclNum": rcl}
    return entry | {name: value for name, value in more.items() if value}


def brief(entry: dict[str, Any]) -> dict[str, Any]:
    """The same process in the list, which has no steps and no number of the government."""
    return {name: value for name, value in entry.items() if name not in ("stages", "rclNum")}


def act(eli: str, force: str | None = "2026-12-31") -> dict[str, Any]:
    """The answer about a published act."""
    publisher, year, position = eli.split("/")
    entry = {
        "ELI": eli,
        "publisher": publisher,
        "year": int(year),
        "pos": int(position),
        "title": f"Ustawa próbna {position}",
        "type": "Ustawa",
        "status": "obowiązujący",
        "promulgation": "2026-12-16",
    }
    return entry | ({"entryIntoForce": force} if force else {})
