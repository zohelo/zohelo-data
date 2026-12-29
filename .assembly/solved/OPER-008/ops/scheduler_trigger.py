#!/usr/bin/env python3
"""The external scheduler clock: Cloudflare Worker `zohelo-scheduler` (#802).

GitHub's `schedule` trigger fires only a fraction of its slots. The Worker in
ops/scheduler_worker/ dispatches the Pipeline run "scheduler: dispatch due runs" on its own
Cron Trigger; the scheduler's catch-up window makes missed or repeated firings harmless.
The Worker dispatches as the organisation's GitHub App: `deploy` sets its secrets APP_CLIENT_ID and
APP_PRIVATE_KEY from the organisation variable ORG_BOT_CLIENT_ID and secret ORG_BOT_PRIVATE_KEY
(and removes the former personal-token secret GITHUB_TOKEN).

Modes (one argument):
  status   the Worker's Cron Triggers and whether its app credentials are set (default; read-only)
  deploy   deploy the Worker (code, variables, Cron Triggers) and set its app credentials
  pause    remove the Cron Triggers (the Worker stays deployed; GitHub's schedule remains;
           a later `deploy` turns them back on)
  resume   restore the Cron Triggers from wrangler.toml
  heartbeat count the Worker's dispatches in the last 24 h (Pipeline runs "scheduler: dispatch due
           runs" started by the org app); exit 1 below HEARTBEAT_MIN, so the scheduled Ops run opens
           an alert when the Worker stops (needs GITHUB_TOKEN with actions: read; read-only)
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
from typing import Any

import requests

from ingestion.common.r2 import req
from ingestion.common.report import annotate

CONFIG = Path(__file__).resolve().parent / "scheduler_worker" / "wrangler.toml"
# The Worker reads the lakehouse; its bucket name comes from the job, so wrangler.toml holds this word instead.
BUCKET_WORD = "set-by-deploy"
WRANGLER = ["npx", "--yes", "wrangler@4.150.0"]
# wrangler and its unpinned npm dependencies see only what they need, never the job's
# lakehouse or GitHub credentials (quality review 16 Oct).
WRANGLER_ENV = (
    "PATH",
    "HOME",
    "LANG",
    "TMPDIR",
    "RUNNER_TEMP",
    "CI",
    "HTTPS_PROXY",
    "HTTP_PROXY",
    "NO_PROXY",
    "NODE_EXTRA_CA_CERTS",
    "SSL_CERT_FILE",
)
# wrangler reads its credentials under its own names; the job holds the organisation names.
WRANGLER_SECRETS = {"CLOUDFLARE_API_TOKEN": "PLATFORM_DEPLOY_TOKEN", "CLOUDFLARE_ACCOUNT_ID": "PLATFORM_ACCOUNT_ID"}
# heartbeat: the Worker fires at :17 and :47 (48 dispatches a day); below this something stopped it.
HEARTBEAT_MIN = 40
GITHUB_LIST_CAP = 1000  # GitHub lists no more than this many runs for one question
SMALLEST_WINDOW = timedelta(minutes=1)  # a window this full cannot be split further
HEARTBEAT_TITLE = "scheduler: dispatch due runs"
HEARTBEAT_ACTOR = "zohelo-automation[bot]"
GITHUB_API = "https://api.github.com"
API = "https://api.cloudflare.com/client/v4/accounts/{account}/workers/scripts/{script}/{part}"


def cloudflare(method: str, part: str, body: list | dict | None = None) -> tuple[int, dict]:
    """Call the Workers API for this Worker's `schedules` or `secrets`."""
    worker = tomllib.loads(CONFIG.read_text())["name"]
    response = requests.request(
        method,
        API.format(account=req("PLATFORM_ACCOUNT_ID"), script=worker, part=part),
        headers={"Authorization": f"Bearer {req('PLATFORM_DEPLOY_TOKEN')}"},
        json=body,
        timeout=30,
    )
    try:
        payload = response.json()
    except ValueError:
        payload = {"errors": [response.text[:300]]}
    return response.status_code, {"result": payload.get("result"), "errors": payload.get("errors")}


def wrangler_env() -> dict[str, str]:
    """The environment for wrangler: the allowlist above plus the Cloudflare credentials."""
    env = {name: os.environ[name] for name in WRANGLER_ENV if name in os.environ}
    return env | {tool: req(org) for tool, org in WRANGLER_SECRETS.items()}


@contextmanager
def deployable() -> Iterator[Path]:
    """The wrangler.toml to deploy: the repository's own, or a copy of the Worker that holds the bucket name."""
    if BUCKET_WORD not in CONFIG.read_text():
        yield CONFIG
        return
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    with tempfile.TemporaryDirectory() as folder:
        for name in (CONFIG.parent.name, "scheduler_parts"):  # the Worker imports ../../scheduler_parts
            if (CONFIG.parents[1] / name).is_dir():
                shutil.copytree(CONFIG.parents[1] / name, Path(folder) / name)
        copy = Path(folder) / CONFIG.parent.name / CONFIG.name
        copy.write_text(copy.read_text().replace(BUCKET_WORD, bucket))
        yield copy


def deploy() -> list[str]:
    """Deploy code, variables and Cron Triggers with wrangler; the dashboard-set secret is kept."""
    try:
        with deployable() as config:
            result = subprocess.run(
                [*WRANGLER, "deploy", "--config", str(config)],
                capture_output=True,
                text=True,
                timeout=600,
                env=wrangler_env(),
            )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("wrangler deploy timed out after 10 minutes") from exc
    if result.returncode != 0:
        raise RuntimeError(f"wrangler deploy failed: {(result.stderr or result.stdout)[-800:]}")
    return [line.strip() for line in result.stdout.splitlines() if "Version ID" in line or "schedule" in line]


def set_app_credentials() -> list[str]:
    """Put the GitHub App credentials on the Worker; drop the old personal token if present."""
    done = []
    pairs = (("APP_CLIENT_ID", req("ORG_BOT_CLIENT_ID")), ("APP_PRIVATE_KEY", req("ORG_BOT_PRIVATE_KEY")))
    for name, credential in pairs:
        status, _ = cloudflare("PUT", "secrets", {"name": name, "text": credential, "type": "secret_text"})
        if status not in (200, 201):
            raise RuntimeError(f"setting {name} failed: HTTP {status}")
        done.append(name)
    for old in ("APP_ID", "GITHUB_TOKEN"):  # replaced by APP_CLIENT_ID / the app
        status, _ = cloudflare("DELETE", f"secrets/{old}")
        done.append(f"{old} removed (HTTP {status})")
    return done


def _stamp(moment: datetime) -> str:
    """A time as GitHub reads it, for example "2026-12-29T03:17:00Z"."""
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_clock(run: dict[str, Any]) -> bool:
    """Whether a Pipeline run was dispatched by the Worker: its title and its actor match."""
    return HEARTBEAT_TITLE in (run.get("display_title") or "") and (
        (run.get("triggering_actor") or {}).get("login") == HEARTBEAT_ACTOR
    )


def _listed(session: requests.Session, repo: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
    """The Pipeline runs created from start to end, as GitHub lists them: at most GITHUB_LIST_CAP."""
    found: list[dict[str, Any]] = []
    for page in range(1, GITHUB_LIST_CAP // 100 + 1):
        response = session.get(
            f"{GITHUB_API}/repos/{repo}/actions/workflows/pipeline.yml/runs",
            params={"created": f"{_stamp(start)}..{_stamp(end)}", "per_page": 100, "page": page},
            timeout=30,
        )
        response.raise_for_status()
        runs = response.json().get("workflow_runs") or []
        found += runs
        if len(runs) < 100:
            break
    return found


def _count_between(session: requests.Session, repo: str, start: datetime, end: datetime) -> int:
    """The dispatches created from start to end; a window that GitHub cannot list whole is split in two."""
    runs = _listed(session, repo, start, end)
    if len(runs) < GITHUB_LIST_CAP:
        return sum(1 for run in runs if _is_clock(run))
    if end - start <= SMALLEST_WINDOW:
        raise RuntimeError(f"more than {GITHUB_LIST_CAP} runs in {SMALLEST_WINDOW}: the count is not complete")
    middle = start + timedelta(seconds=(end - start).total_seconds() // 2)
    return _count_between(session, repo, start, middle) + _count_between(
        session, repo, middle + timedelta(seconds=1), end
    )


def heartbeat_count(now: datetime | None = None) -> int:
    """Pipeline runs created in the last 24 h that the Worker dispatched (title and actor match)."""
    end = now or datetime.now(UTC)
    repo = os.environ.get("GITHUB_REPOSITORY") or "zohelo/zohelo-data"
    session = requests.Session()
    session.headers.update({"Authorization": f"Bearer {req('GITHUB_TOKEN')}", "Accept": "application/vnd.github+json"})
    return _count_between(session, repo, end - timedelta(hours=24), end)


def heartbeat() -> int:
    """Notice with the 24 h dispatch count; exit 1 (an alert on a scheduled run) when it is too low."""
    try:
        count = heartbeat_count()
    except (RuntimeError, requests.RequestException) as exc:
        annotate("error", "scheduler heartbeat", {"error": str(exc)})
        return 1
    low = count < HEARTBEAT_MIN
    title = "scheduler heartbeat: the clock is silent" if count == 0 else "scheduler heartbeat"
    annotate("error" if low else "notice", title, {"dispatches in 24 h": count, "minimum": HEARTBEAT_MIN})
    return 1 if low else 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    mode = argv[0] if argv else "status"
    if mode == "heartbeat":
        return heartbeat()
    out: dict = {"mode": mode}
    try:
        if mode == "deploy":
            out["deployed"] = deploy()
            out["app_credentials_written"] = set_app_credentials()
        elif mode == "pause":
            out["put"] = cloudflare("PUT", "schedules", [])
        elif mode == "resume":
            crons = tomllib.loads(CONFIG.read_text())["triggers"]["crons"]
            out["put"] = cloudflare("PUT", "schedules", [{"cron": c} for c in crons])
        elif mode != "status":
            raise RuntimeError(f"unknown mode {mode!r} (status, deploy, pause, resume, heartbeat)")
        status, body = cloudflare("GET", "schedules")
        out["schedules"] = {"status": status, **body}
        listed_status, listed = cloudflare("GET", "secrets")
        names = [s.get("name") for s in listed["result"] or []]
        out["app_credentials_set"] = {"APP_CLIENT_ID", "APP_PRIVATE_KEY"} <= set(names)
        out["old_personal_token_present"] = "GITHUB_TOKEN" in names
        failed = status != 200 or listed_status != 200 or ("put" in out and out["put"][0] != 200)
    except (RuntimeError, requests.RequestException) as exc:
        out["error"], failed = str(exc), True
    annotate("error" if failed else "notice", "scheduler trigger", out)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
