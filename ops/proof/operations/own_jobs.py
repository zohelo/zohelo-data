"""Scenario check of OPER-047: a step with keys of its own gets a job of its own in ops.yml.

Written by the architect together with the workflow. sign_ins and second_copy see their keys and no other job does.
"""

from __future__ import annotations

import re
from typing import Any

from ops.proof.cases import Cases
from ops.proof.conditions import event, running
from ops.proof.workflow import starts, steps, workflow

PROVES = [".github/workflows/ops.yml"]
OPS = "ops.yml"
BEFORE = ["40 4 * * 1", "20 5 * * 1", "0 5 * * *", "30 5 * * 1", "40 5 * * 1", "50 5 * * 1", "5 6 * * *", "10 6 * * 0"]
STORAGE = {"STORAGE_WRITE_ACCESS_KEY", "STORAGE_WRITE_SECRET_KEY", "STORAGE_ENDPOINT_URL"}
STORAGE |= {"STORAGE_LANDING_BUCKET_NAME", "STORAGE_LAKEHOUSE_BUCKET_NAME"}
DRIVE = {"SECOND_COPY_CLIENT_ID", "SECOND_COPY_CLIENT_SECRET", "SECOND_COPY_REFRESH_TOKEN"}


def names(job: str) -> list[str]:
    """Every setting that a job and its steps get."""
    given: dict[str, Any] = workflow(OPS)["jobs"][job]
    return sorted({*given.get("env", {}), *(name for step in given["steps"] for name in step.get("env", {}))})


def elsewhere(words: str, own: str) -> list[str]:
    """The other jobs that name this key."""
    jobs = workflow(OPS)["jobs"]
    return [job for job, given in jobs.items() if job != own and re.search(rf"secrets\.{words}", str(given))]


def by_hand(script: str) -> str:
    """The jobs that run when this name is given by hand."""
    return ", ".join(running(OPS, event(script=script), {"needs.resolve.outputs.script": script}))


def commands(words: str, day: int = 3, there: bool = True) -> str:
    """What the step with these words starts on this day of a month, with its program or without it."""
    [step] = steps(OPS, words)
    assert "[ -f ops/" in step["run"], "the step does not ask for its program"
    run = step["run"].replace("[ -f ops/", "[ -n ops/" if there else "[ -z ops/").replace("$(date -u +%-d)", str(day))
    return ", ".join(starts({**step, "run": run}))


def main() -> int:
    """All scenarios of OPER-047."""
    cases = Cases()
    one, two, three = "S-OPER-047-1", "S-OPER-047-2", "S-OPER-047-3"
    own = sorted(["PLATFORM_ACCOUNT_ID", "PLATFORM_DEPLOY_TOKEN", "GITHUB_TOKEN", "PYTHONPATH"])
    cases.same(one, "the settings of sign_ins", found=lambda: names("sign_ins"), expected=own)
    copies = sorted({*STORAGE, *DRIVE, "GITHUB_TOKEN", "PYTHONPATH"})
    cases.same(one, "the settings of second_copy", found=lambda: names("second_copy"), expected=copies)
    cases.same(
        one,
        "other jobs with a key of the second copy",
        found=lambda: elsewhere("SECOND_COPY_", "second_copy"),
        expected=[],
    )
    may = {"contents": "read", "issues": "write"}
    for job in ("sign_ins", "second_copy"):
        cases.same(
            one, f"what {job} may do", found=lambda job=job: workflow(OPS)["jobs"][job]["permissions"], expected=may
        )
    cases.same(
        two,
        'PLATFORM_DEPLOY_TOKEN in the job "due"',
        found=lambda: "PLATFORM_DEPLOY_TOKEN" in names("due"),
        expected=False,
    )
    for cron, job in (("35 5 * * *", "sign_ins"), ("10 7 * * 6", "second_copy"), ("20 * * * *", "due")):
        cases.same(three, f"at {cron}", found=lambda cron=cron: running(OPS, event(cron=cron)), expected=[job])
    for job in ("sign_ins", "second_copy"):
        cases.same(three, f"by hand, script={job}", found=lambda job=job: by_hand(job), expected=f"{job}, resolve")
        cases.same(
            three,
            f"{job} from a branch",
            found=lambda job=job: job in running(OPS, event(branch="b", script=job)),
            expected=False,
        )
    known = {"needs.resolve.outputs.script": "expire_snapshots"}
    cases.same(
        three, "an old time", found=lambda: running(OPS, event(cron="40 4 * * 1"), known), expected=["resolve", "ops"]
    )
    programs(cases)
    crons = [item["cron"] for item in workflow(OPS)[True]["schedule"]]
    cases.same("S-OPER-047-5", "times that are lost", found=[cron for cron in BEFORE if cron not in crons], expected=[])
    return cases.end()


def programs(cases: Cases) -> None:
    """What each job starts."""
    four = "S-OPER-047-4"
    for words, line in (
        ("sign_ins", "python -m ops.access.sign_ins"),
        ("second_copy copy", "python -m ops.cost.second_copy copy"),
    ):
        cases.same(four, words, found=lambda words=words: commands(words), expected=line)
        cases.same(four, f"{words}, not there yet", found=lambda words=words: commands(words, there=False), expected="")
    back = "python -m ops.cost.second_back test"
    cases.same(four, "day 7", found=lambda: commands("second_back", 7), expected=back)
    cases.same(four, "day 8", found=lambda: commands("second_back", 8), expected="")


if __name__ == "__main__":
    raise SystemExit(main())
