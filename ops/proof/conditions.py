"""Which jobs of a workflow run for an event: works out their line "if" as GitHub does.

    from ops.proof.conditions import event, running

    running("ops.yml", event(cron="35 5 * * *"))        ["sign_ins"]
    running("ops.yml", event(script="codeql"), {"needs.resolve.outputs.script": "codeql"})

It knows ==, !=, &&, ||, !, brackets, texts in single quotes, and names; a name without a value is empty. A job that
needs one that does not run is left out, as on GitHub.
"""

from __future__ import annotations

import re
from typing import Any

from ops.proof.workflow import workflow

TOKEN = re.compile(r"\s*('(?:[^']|'')*'|==|!=|&&|\|\||!|\(|\)|[A-Za-z_][\w.-]*)")
WORDS = {"&&": " and ", "||": " or ", "!": " not ", "==": "==", "!=": "!=", "(": "(", ")": ")"}


def event(cron: str = "", branch: str = "main", **inputs: str) -> dict[str, str]:
    """A start by the clock at this line of the schedule, or by hand with these inputs."""
    return {
        "github.ref": f"refs/heads/{branch}",
        "github.ref_name": branch,
        "github.event_name": "schedule" if cron else "workflow_dispatch",
        "github.event.schedule": cron,
        **{f"inputs.{name}": value for name, value in inputs.items()},
    }


def holds(condition: Any, values: dict[str, str]) -> bool:
    """Whether a line "if" is true for these values."""
    text = re.sub(r"^\$\{\{(.*)\}\}$", r"\1", str(condition).strip(), flags=re.DOTALL)
    parts, at = [], 0
    while at < len(text.rstrip()):
        found = TOKEN.match(text, at)
        assert found, f"ops/proof/conditions.py does not know: {text[at:]}"
        word, at = found[1], found.end()
        if word in WORDS:
            parts.append(WORDS[word])
        elif word.startswith("'"):
            parts.append(repr(word[1:-1].replace("''", "'")))
        else:
            parts.append(repr(values.get(word, "")))
    return bool(eval("".join(parts), {"__builtins__": {}}))  # only texts and the signs of WORDS


def running(name: str, values: dict[str, str], more: dict[str, str] | None = None) -> list[str]:
    """The jobs that run, in the order of the file."""
    known, found = {**values, **(more or {})}, list[str]()
    for job, given in workflow(name)["jobs"].items():
        needs = given.get("needs", [])
        needed = [needs] if isinstance(needs, str) else needs
        if all(one in found for one in needed) and holds(given.get("if", "'yes'"), known):
            found.append(job)
    return found
