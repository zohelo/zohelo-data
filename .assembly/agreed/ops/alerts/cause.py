"""One alert per cause (OPER-009): an open issue with the label "alert".

An alert has four parts in plain words: what failed, since when, what is affected, what to do and who. For example
"stat.example does not answer since 24 Dec. 5 sources keep their last data. Nobody has to act; the next try is on 31
Dec." or "NBP needs your answer since 24 Dec. 1 source keeps its last data. The owner has to act: write to NBP."
"""

from typing import Any

LABEL = "alert"
WHO = ("maintainer", "the owner", "nobody")


def raise_alert(
    cause: str, what: str, since: str, affected: str, to_do: str, who: str = "maintainer", today: str = ""
) -> None:
    """Opens the one alert of the cause, or adds a line with the day to the open one, once a day.

    cause: a short name that stays the same, such as "access:/api/x" or "publisher:stat.example". what: without a day
    and without a full stop. since and today: "YYYY-MM-DD"; today is the day of the clock when left out. to_do: for
    "nobody" what happens next. A key in an address is replaced: "https://x.example/a?key=***". requests.HTTPError when
    GitHub refuses."""


def close_alert(cause: str, run: str = "") -> None:
    """Closes the open alert of the cause with a link to the good run (its number or address); nothing when there is
    none. Any person may close it too; then the next failure opens a new one."""


def open_alerts() -> list[dict[str, Any]]:
    """The open alerts, the oldest first: {"cause", "what", "since", "affected", "to_do", "who", "number"}. An issue
    with
    the label that names no cause has "" in cause and its title in what."""
