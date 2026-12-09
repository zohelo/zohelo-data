"""Read-only Dev probe for Gold redesign P4 PR 1/2 (#3668): the inputs of the subject-area assignment.

Prints tagged lines to the job log (read with the GitHub API; nothing is written to R2):
  @@CUR|source|block|measure_key|kpi_keys|series   activated curated measures (gold.dim_measure)
  @@BLK|source|block|measures|series|block_name    per-block (D35) measures per block (gold.<source>_measures)
  @@BDL|id|parent|has_variables|name               GUS BDL subject tree (the extractor's control file)
  @@DBW|indicator|path                             GUS DBW indicator tree (one request to the website tree)
  @@EST|code|path codes|path titles                Eurostat table of contents (one request), activated datasets
Deleted before the merge.
"""

from __future__ import annotations

import json
import sys
import traceback

import requests

from ingestion.common.r2 import req, s3
from ingestion.common.report import annotate
from ops import gold_keys
from warehouse import observations

USER_AGENT = "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"


def out(tag: str, *values) -> None:
    print("@@" + tag + "|" + "|".join("" if v is None else str(v).replace("|", "/").replace("\n", " ") for v in values))


def main() -> int:
    notes: dict = {}
    con = gold_keys.connect()
    try:
        rows = con.execute(
            "select source_system, block_id, measure_key, kpi_keys, series from r2.gold.dim_measure where activated "
            "order by 1, 2, 3"
        ).fetchall()
        for r in rows:
            out("CUR", *r)
        notes["curated_measures"] = len(rows)
        blocks: set[str] = set()
        per_source = {}
        for source in sorted(observations.SOURCES):
            table = observations.table_ids(source)["measures"][1]
            try:
                found = con.execute(
                    f"select block_id, count(*), sum(series), any_value(block_name) from r2.gold.{table} "
                    "group by 1 order by 1"
                ).fetchall()
            except Exception as exc:
                per_source[source] = f"error {type(exc).__name__}"
                continue
            per_source[source] = [len(found), sum(r[1] for r in found)]
            for r in found:
                out("BLK", source, *r)
                if source == "eurostat":
                    blocks.add(str(r[0]).upper())
        notes["per_block"] = per_source
    finally:
        con.close()

    try:
        body = s3().get_object(Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Key="_control/gus_bdl/subjects.json")
        tree = json.loads(body["Body"].read())
        notes["bdl_tree"] = {"walked_at": tree.get("walked_at"), "subjects": len(tree["subjects"])}
        for s in tree["subjects"]:
            out("BDL", s.get("id"), s.get("parentId"), s.get("hasVariables"), s.get("name"))
    except Exception as exc:
        traceback.print_exc()
        notes["bdl_tree"] = f"error {exc}"

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    try:
        from ingestion.to_landing.gus_dbw.extract import WEB, get, indicators

        tree = get(session, f"{WEB}/api_app/wsk/getIndicatorsTree").json()
        found = indicators(tree)
        notes["dbw_tree"] = len(found)
        for i in found:
            out("DBW", i["indicator_id"], " > ".join(p or "" for p in i["path"]), i["name"])
    except Exception as exc:
        traceback.print_exc()
        notes["dbw_tree"] = f"error {exc}"

    try:
        response = session.get(
            "https://ec.europa.eu/eurostat/api/dissemination/catalogue/toc/txt", params={"lang": "en"}, timeout=120
        )
        response.raise_for_status()
        lines = response.content.decode("utf-8-sig").splitlines()
        stack: list[tuple[int, str, str]] = []
        seen: dict[str, int] = {}
        for line in lines[1:]:
            parts = [p.strip('"') for p in line.split("\t")]
            if len(parts) < 3:
                continue
            title, code, kind = parts[0], parts[1].strip(), parts[2].strip()
            level = (len(title) - len(title.lstrip(" "))) // 4
            while stack and stack[-1][0] >= level:
                stack.pop()
            if kind == "folder":
                stack.append((level, code, title.strip()))
                continue
            key = code.upper()
            if key in blocks and seen.get(key, 0) < 2:
                seen[key] = seen.get(key, 0) + 1
                out("EST", key, "/".join(s[1] for s in stack), " / ".join(s[2] for s in stack))
        notes["eurostat_toc"] = {"lines": len(lines), "activated_found": len(seen), "activated": len(blocks)}
        for key in sorted(blocks - set(seen)):
            out("ESTMISS", key)
    except Exception as exc:
        traceback.print_exc()
        notes["eurostat_toc"] = f"error {exc}"
    annotate("notice", "p4 probe", notes)
    print(json.dumps(notes, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
