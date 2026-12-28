"""Which parts of a table are asked for, and which are stored already."""

from __future__ import annotations

from datetime import UTC, datetime
from hashlib import sha256
import json
import os
import time
from typing import Any

from ingestion.common.r2 import read_receipt, req, s3
from ingestion.to_landing.gus_bdl.api import Bdl, token
from ingestion.to_landing.gus_bdl.inspect import DATA

WEB = "https://bdl.stat.gov.pl/bdl"


TREE_KEY = "_control/gus_bdl/subjects.json"  # lakehouse bucket; a control file, not source data

TREE_DAYS = 7

TREE_WAIT_SECONDS = 15 * 60  # a job that does not walk waits this long for job 0's first tree


def subject_tree(api: Bdl, walk: bool = True) -> list[dict[str, Any]]:
    """Every BDL subject (id, name, parentId, hasVariables), walked from the API at most once a
    week and kept as a control file, so parallel jobs and repeated runs do not spend the key's
    12 h limit on the same ~400-request walk (#899 review).

    walk=False (jobs 1…n-1 of a parallel run): never walk while a tree is held, however old;
    job 0 renews it. Three jobs walking at once exceeded the key's 500 requests per 15 min
    (#3557). With no tree held at all, wait for job 0's, then walk as a last resort."""
    import botocore.exceptions

    client, bucket = s3(), req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    waited_until = time.monotonic() + (0 if walk else TREE_WAIT_SECONDS)
    while True:
        try:
            held = json.loads(client.get_object(Bucket=bucket, Key=TREE_KEY)["Body"].read())
            if not walk or (datetime.now(UTC) - datetime.fromisoformat(held["walked_at"])).days < TREE_DAYS:
                return held["subjects"]
        except (botocore.exceptions.ClientError, KeyError, ValueError):
            pass
        if time.monotonic() >= waited_until:
            break
        time.sleep(30)
    keep = ("id", "name", "parentId", "hasVariables", "levels", "years")
    subjects = [{k: s.get(k) for k in keep} for s in api.all_subjects()]
    body = {"walked_at": datetime.now(UTC).isoformat(), "subjects": subjects}
    client.put_object(Bucket=bucket, Key=TREE_KEY, Body=json.dumps(body, ensure_ascii=False).encode())
    return subjects


def entry(api: Bdl, subject: dict[str, Any], parents: dict[str, str]) -> dict[str, Any]:
    """A subgroup with its export URL (K/G/P numbers); parents maps a group to its category."""
    group = subject["parentId"]
    if group not in parents:
        parents[group] = api.get(f"/subjects/{group}", lang="pl")["parentId"]
    category = parents[group]
    return {
        "id": subject["id"],
        "name": subject.get("name", ""),
        "subject": subject,
        "url": f"{WEB}/dane/podgrup/wymiary/{category[1:]}/{group[1:]}/{subject['id'][1:]}",
    }


def missing_subgroups(
    api: Bdl, held: dict[str, str], only: list[str] | None = None, walk: bool = True
) -> list[dict[str, Any]]:
    """Subgroups with no complete Landing version (only: just these, without listing every subgroup;
    walk: subject_tree may renew the tree)."""
    if only:
        parents: dict[str, str] = {}
        subjects = [api.get(f"/subjects/{sid}", lang="pl") for sid in only]
    else:
        tree = subject_tree(api, walk)
        parents = {s["id"]: s["parentId"] for s in tree if not s.get("hasVariables")}
        subjects = [s for s in tree if s.get("hasVariables")]
    return [entry(api, subject, parents) for subject in subjects if subject["id"] not in held]


SETTLED_JS = """() => {
    const m = window.Sys?.WebForms?.PageRequestManager?.getInstance?.();
    return !m?.get_isInAsyncPostBack?.();
}"""


def settle(page) -> None:
    """Wait until the page's ASP.NET partial postback has finished."""
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_function(SETTLED_JS, timeout=60_000)
    page.wait_for_timeout(300)
    page.wait_for_function(SETTLED_JS, timeout=60_000)


CELL_BUDGET = 80_000  # information × units in one table; part of the plan, so a constant

# 250 × 648 = 162k worked in the administrative layout (21 and 23 Oct, ~4 min a part), 400 × 648
# failed; with 3–6 parallel sessions the dense first parts (Poland, voivodeships) failed at 150k
# (P4013, P1775, P3438, 23 Oct); 80k parts worked on 21 Oct.
MAX_UNITS = 250

LAYOUT = "ctl00_ContentPlaceHolder_ukladTeryt"

UNITS = "ctl00_ContentPlaceHolder_terytList_UnitsList"


def layouts(page) -> list[str]:
    """The territorial layouts offered (statistical, administrative, functional)."""
    return page.evaluate(
        f"""() => {{ const it = window.$find('{LAYOUT}').get_items();
        return Array.from({{length: it.get_count()}}, (_, i) => it.getItem(i).get_text().trim()); }}"""
    )


def set_layout(page, label: str) -> None:
    current = lambda: page.evaluate(f"() => window.$find('{LAYOUT}').get_text().trim()")  # noqa: E731
    if current() == label:
        return
    page.locator(f"#{LAYOUT}_Arrow").click()
    page.locator(".rcbItem").filter(has_text=label).first.click()
    settle(page)
    page.wait_for_function(f"() => (window.$find('{UNITS}')?.get_items?.()?.get_count?.() || 0) > 0", timeout=45_000)
    if current() != label:
        raise RuntimeError(f"territorial layout {label!r} did not stay selected")


def unit_values(page) -> list[str]:
    return page.evaluate(
        f"""() => {{ const it = window.$find('{UNITS}').get_items();
        return Array.from({{length: it.get_count()}}, (_, i) => String(it.getItem(i).get_value())); }}"""
    )


ADMINISTRATIVE = "Układ administracyjny"


def unit_items(page) -> list[tuple[str, str]]:
    """(value, visible name) of every unit listed in the current layout."""
    return page.evaluate(
        f"""() => {{ const it = window.$find('{UNITS}').get_items();
        return Array.from({{length: it.get_count()}}, (_, i) =>
            [String(it.getItem(i).get_value()), it.getItem(i).get_text().trim()]); }}"""
    )


def plan_parts(page, information: int) -> list[dict[str, Any]]:
    """Territory parts of a subgroup too large for one table, in chunks of at most
    CELL_BUDGET / information units: every unit of the administrative layout, then only the
    units of the other layouts (statistical, functional) not already listed by name — the
    other layouts repeat Poland, voivodeships, powiats and gminas, and a part takes ~4 min."""
    size = max(1, min(MAX_UNITS, CELL_BUDGET // max(1, information)))
    labels = layouts(page)
    order = [ADMINISTRATIVE] + [label for label in labels if label != ADMINISTRATIVE]
    seen: set[str] = set()
    parts = []
    for label in order:
        if label not in labels:
            continue
        set_layout(page, label)
        items = unit_items(page)
        values = [value for value, name in items if name not in seen]
        seen.update(name for _, name in items)
        parts += [{"layout": label, "territories": values[i : i + size]} for i in range(0, len(values), size)]
    return parts


def landed_parts(client, bucket: str, subgroup_id: str, version_token: str) -> dict[int, set[int]]:
    """Part indexes in Landing for this subgroup version, by announced part total."""
    out: dict[int, set[int]] = {}
    prefix = f"{DATA}{subgroup_id}/{version_token}__"
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        for o in page.get("Contents", []):
            if o["Key"].endswith(".receipt.json"):
                part = json.loads(read_receipt(client, bucket, o["Key"])).get("part") or {}
                out.setdefault(int(part.get("total", 1)), set()).add(int(part.get("index", 1)))
    return out


def land(
    client,
    bucket: str,
    subgroup: dict[str, Any],
    version: datetime | None,
    result: dict[str, Any],
    index: int = 1,
    total: int = 1,
    selection: dict[str, Any] | None = None,
) -> str:
    """Write one ZIP and its receipt to Landing; returns the data key."""
    body = result["path"].read_bytes()
    digest = sha256(body).hexdigest()
    now = datetime.now(UTC)
    version_token = token(version)
    suffix = f"__part-{index:03d}" if total > 1 else ""
    key = f"{DATA}{subgroup['id']}/{version_token}__{now.strftime('%Y%m%dT%H%M%SZ')}{suffix}.zip"
    client.put_object(Bucket=bucket, Key=key, Body=body, ContentType="application/zip", Metadata={"sha256": digest})
    receipt = {
        "schema_version": 2,
        "kind": "gus_bdl_landing",
        "source_id": "gus_bdl",
        "area": "data",
        "channel": "web_export",
        "subgroup_id": subgroup["id"],
        "sha256": digest,
        "size_bytes": len(body),
        "object": {"bucket": bucket, "key": key},
        "source_version": version.isoformat() if version else None,
        "version_token": version_token,
        "ingested_at": now.isoformat().replace("+00:00", "Z"),
        "export_file_name": result["export_file_name"],
        "selected_information": result["information"],
        "source_url": subgroup["url"],
        "code_sha": os.environ.get("GITHUB_SHA", ""),
        "part": {"index": index, "total": total, "selection": selection or {}},
    }
    client.put_object(
        Bucket=bucket,
        Key=key[: -len(".zip")] + ".receipt.json",
        ContentType="application/json",
        Body=json.dumps(receipt, indent=2, sort_keys=True).encode(),
    )
    result["path"].unlink(missing_ok=True)
    return key
