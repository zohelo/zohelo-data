"""Read-only shape probe of the owner's UOKiK export (#3330, test branch only, never merged).

Reads 01_landing/uokik_decisions/snapshot/data/uokik.json from the Landing bucket and prints KEY NAMES, SHAPES AND
COUNTS ONLY: never a cell's text, a category name or a decision number (parties can be natural persons). Shapes are
letters -> A/a, digits -> 9. Writes nothing.
"""

from __future__ import annotations

from collections import Counter
import html
import json
import re

from ingestion.common.r2 import req, s3
from ingestion.common.report import annotate

KEY = "01_landing/uokik_decisions/snapshot/data/uokik.json"
BRACKET = re.compile(r"\[?(<[^>]*>)\]?")
NUMBER = re.compile(
    r"^[A-ZĄĆĘŁŃÓŚŹŻ]{1,6}(?:i[A-ZĄĆĘŁŃÓŚŹŻ]{1,3})?\d?(?:-[A-ZĄĆĘŁŃÓŚŹŻ]{1,6})*(?: ?[-–] ?| )\d{1,5}(?:[-/.]\d{1,5}){0,4}"
    r"(?:/[A-Z]{1,4})?$"
)
DATE = re.compile(r"^\d{2}\.\d{2}\.\d{4}$")
LABEL = re.compile(r"^[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż]{2,15}(?: [a-ząćęłńóśźż]{2,15}){0,2}:$")


def shape(text: str) -> str:
    out = re.sub(r"[A-ZĄĆĘŁŃÓŚŹŻ]", "A", text)
    out = re.sub(r"[a-ząćęłńóśźż]", "a", out)
    out = re.sub(r"\d", "9", out)
    out = re.sub(r"A{2,}", "AA", re.sub(r"a{2,}", "aa", out))
    return out[:30]


def kinds(column: dict) -> str:
    return "+".join(sorted(k for k in column if not k.startswith("@")))


def texts(column: dict) -> list[str]:
    out = []
    for kind in ("text", "number", "datetime"):
        if kind in column:
            out.append(str(column[kind].get("0", "")))
    if "textlist" in column:
        out.extend(str(i.get("0", "")) for i in column["textlist"].get("text", []))
    return out


def nodes(cell: str) -> list[str]:
    clean = BRACKET.sub(r"\1", cell)
    return [n for n in (" ".join(html.unescape(x).split()) for x in re.split(r"(?s)<[^>]*>", clean)) if n]


def main() -> int:
    client = s3()
    raw = client.get_object(Bucket=req("STORAGE_LANDING_BUCKET_NAME"), Key=KEY)["Body"].read()
    out: dict = {"bytes": len(raw)}
    try:
        doc = json.loads(raw)
        out["strict_json"] = True
    except ValueError:
        doc = json.loads(raw.decode("utf-8", "replace"), strict=False)
        out["strict_json"] = False
    out["top_keys"] = sorted(doc)
    out["header"] = {k: doc[k] for k in doc if k.startswith("@") and k not in ("@timestamp",)}
    entries = doc.get("viewentry", [])
    out["entries"] = len(entries)
    keysets, columns, nonempty, unid_by_depth, desc_by_depth = Counter(), Counter(), Counter(), Counter(), Counter()
    labels, label_first, value_inline, num_shapes, date_shapes = Counter(), Counter(), Counter(), Counter(), Counter()
    status, extra_nodes, entities, cat_desc, cat_docs, unids = Counter(), Counter(), Counter(), {}, Counter(), Counter()
    cat = None
    for e in entries:
        depth = len(str(e.get("@position", "")).split("."))
        keysets[f"d{depth}:" + ",".join(sorted(e))] += 1
        unid_by_depth[f"d{depth}:{bool(e.get('@unid'))}"] += 1
        desc_by_depth[f"d{depth}:{'@descendants' in e}"] += 1
        filled = 0
        for c in e.get("entrydata", []):
            t = [x for x in texts(c) if x.strip()]
            columns[f"d{depth}:col{c.get('@columnnumber')}:{c.get('@name')}:{kinds(c)}:{'filled' if t else 'empty'}"] += 1
            filled += bool(t)
            if depth < 3:
                for x in t:
                    entities[f"d{depth}:{'&' in x}:{'[' in x}:{'<' in x}"] += 1
        nonempty[f"d{depth}:{filled}"] += 1
        if depth == 1:
            cat = e["@position"]
            cat_desc[cat] = int(e.get("@descendants", -1))
        if depth == 3:
            cat_docs[cat] += 1
            unids[str(e.get("@unid", "")).upper()] += 1
            cells = [x for c in e.get("entrydata", []) for x in texts(c) if x.strip()]
            ns = [n for cell in cells for n in nodes(cell)]
            label_first[LABEL.match(ns[0]) is not None and ns[0] if ns and len(ns[0]) < 20 else "other"] += 1
            got: dict[str, str | None] = {"Numer decyzji:": None, "Data decyzji:": None}
            for i, n in enumerate(ns):
                for lab in got:
                    if n.startswith(lab):
                        rest = n[len(lab):].strip()
                        value_inline[f"{lab}{'inline' if rest else 'next'}"] += 1
                        got[lab] = rest or (ns[i + 1] if i + 1 < len(ns) else "")
                if LABEL.match(n):
                    labels[n] += 1
            after_date = 0
            if got["Data decyzji:"] is not None:
                idx = next(i for i, n in enumerate(ns) if n.startswith("Data decyzji:"))
                skip = 1 if ns[idx][len("Data decyzji:"):].strip() else 2
                after_date = len(ns) - idx - skip
            extra_nodes[after_date] += 1
            number, date = got["Numer decyzji:"], got["Data decyzji:"]
            if number is None:
                status["number_missing"] += 1
            elif NUMBER.match(number):
                status["number_ok"] += 1
            else:
                status["number_bad"] += 1
                num_shapes[shape(number)] += 1
            if date is None:
                status["date_missing"] += 1
            elif DATE.match(date):
                status["date_ok"] += 1
            else:
                status["date_bad"] += 1
                date_shapes[shape(date)] += 1
    out.update({
        "keysets": dict(keysets), "unid_by_depth": dict(unid_by_depth), "descendants_by_depth": dict(desc_by_depth),
        "columns": dict(columns), "filled_columns_per_entry": dict(nonempty), "markup_in_category_year_cells": dict(entities),
        "first_node": dict(label_first.most_common(8)), "labels_20plus": {k: v for k, v in labels.most_common(20) if v >= 20},
        "value_position": dict(value_inline), "status": dict(status), "bad_number_shapes": dict(num_shapes.most_common(15)),
        "bad_date_shapes": dict(date_shapes.most_common(8)), "nodes_after_date_value": dict(sorted(extra_nodes.items())[:12]),
        "categories": len(cat_desc), "categories_docs_ne_descendants": [k for k in cat_desc if cat_desc[k] != cat_docs[k]],
        "docs": sum(cat_docs.values()), "distinct_unids": len(unids), "unids_twice": sum(1 for v in unids.values() if v == 2),
        "unids_more": sum(1 for v in unids.values() if v > 2),
    })  # fmt: skip
    print("PROBE", json.dumps(out, ensure_ascii=False), flush=True)
    for part in ("header keysets unid_by_depth descendants_by_depth", "columns filled_columns_per_entry markup_in_category_year_cells",
                 "first_node labels_20plus value_position status", "bad_number_shapes bad_date_shapes nodes_after_date_value",
                 "bytes strict_json top_keys entries categories categories_docs_ne_descendants docs distinct_unids unids_twice unids_more"):  # fmt: skip
        annotate("notice", f"uokik shape probe: {part.split()[0]}", {k: out.get(k) for k in part.split()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
