"""Three things that many proofs need: alerts that are only noted, a pretend internet, and the lines of a steps.yaml.

with alerts() as raised:                       ops/alerts/cause.py by its agreed names, nothing goes to GitHub
    main()                                     the program is imported inside the block, one block for a proof
raised.open == {"access:/api/x": "/api/x answers without a pass"}, raised.closed == ["access:/"]

with web(lambda request: (200, {"ok": True})) as asked:       every request made with the package requests
    main()
[request.url for request in asked]

step("ops/access/steps.yaml", "access.refusals") == "ops.access.refusals:main, after a deploy"
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
import importlib
import io
import json
from pathlib import Path
from typing import Any
from unittest import mock

import requests
import yaml

from ops.proof.stand_in import stand_in

ROOT = Path(__file__).resolve().parents[2]


class Alerts:
    """What a program told ops/alerts/cause.py."""

    def __init__(self) -> None:
        self.open: dict[str, str] = {}
        self.closed: list[str] = []
        self.calls: list[dict[str, str]] = []

    def clear(self) -> None:
        """Forgets everything, for the next case."""
        self.__init__()  # type: ignore[misc]

    def raise_alert(
        self, cause: str, what: str, since: str, affected: str, to_do: str, who: str = "maintainer"
    ) -> None:
        """Notes the alert."""
        self.open[cause] = what
        self.calls.append(
            {"cause": cause, "what": what, "since": since, "affected": affected, "to_do": to_do, "who": who}
        )

    def close_alert(self, cause: str, run: str = "") -> None:
        """Notes the end of an alert."""
        self.open.pop(cause, None)
        self.closed.append(cause)


@contextmanager
def alerts() -> Iterator[Alerts]:
    """Alerts are noted instead of written to GitHub, for as long as the block runs."""
    noted = Alerts()
    with stand_in("ops.alerts.cause", raise_alert=noted.raise_alert, close_alert=noted.close_alert):
        yield noted


@contextmanager
def web(answer: Callable[[requests.PreparedRequest], tuple[Any, ...]]) -> Iterator[list[requests.PreparedRequest]]:
    """`answer` gets each request and gives (number, content) or (number, content, headers); a content that is no text
    and no bytes is sent as JSON. An error that it raises is the answer of the network."""
    asked: list[requests.PreparedRequest] = []

    def send(_: Any, request: requests.PreparedRequest, **__: Any) -> requests.Response:
        asked.append(request)
        status, content, *headers = answer(request)
        found = requests.Response()
        found.status_code, found.request, found.url = status, request, str(request.url)
        found.headers.update(headers[0] if headers else {})
        if not isinstance(content, bytes):
            content = (content if isinstance(content, str) else json.dumps(content)).encode()
        found.raw = io.BytesIO(content)
        return found

    with mock.patch.object(requests.adapters.HTTPAdapter, "send", send), mock.patch("time.sleep"):
        yield asked


def step(file: str, name: str) -> str:
    """The line of a step: "<module>:<function>" and after a comma its time or "after: <step>"; the function exists."""
    line = (yaml.safe_load((ROOT / file).read_text(encoding="utf-8")) or {}).get(name)
    if line is None:
        return f"{file} has no {name}"
    entry = {"run": line} if isinstance(line, str) else line
    module, _, function = entry["run"].partition(":")
    if not callable(getattr(importlib.import_module(module), function, None)):
        return f"{module} has no function {function}"
    after = f"after: {entry['after']}" if "after" in entry else ""
    return ", ".join(text for text in (entry["run"], entry.get("when", ""), after) if text)
