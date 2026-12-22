#!/usr/bin/env python3
"""Facts about source definitions: register entries and source declarations. No interpretation.
Usage: source_facts.py <zohelo-data clone> <out.json>"""
import sys, json, glob, os, re, collections, yaml
root, out = sys.argv[1], sys.argv[2]
def load(pattern):
    r = {}
    for f in sorted(glob.glob(os.path.join(root, pattern))):
        r[os.path.relpath(f, root)] = yaml.safe_load(open(f, encoding="utf-8"))
    return r
reg = load("ingestion/register/*.yaml"); src = load("ingestion/sources/*.yaml")
def paths(d, prefix=""):
    for k, v in d.items():
        p = prefix + str(k); yield p, v
        if isinstance(v, dict) and prefix.count(".") < 1: yield from paths(v, p + ".")
def fields(docs):
    c = collections.Counter(); vals = collections.defaultdict(collections.Counter); types = collections.defaultdict(collections.Counter)
    for d in docs.values():
        for p, v in paths(d):
            c[p] += 1; types[p][type(v).__name__] += 1
            if isinstance(v, (str, bool)) and len(str(v)) <= 40: vals[p][str(v)] += 1
    return {p: dict(present=n, of=len(docs), types=dict(types[p]),
                    values=dict(vals[p]) if vals[p] and len(vals[p]) <= 15 else None) for p, n in sorted(c.items())}
ids = {d["id"]: (f, d) for f, d in reg.items()}
sysnames = {os.path.basename(f)[:-5]: d for f, d in src.items()}
text = {f: open(os.path.join(root, f), encoding="utf-8").read() for f in src}
cited = {f: sorted(set(re.findall(r"\b([A-Z]{2,4}(?:-[A-Z]{2,4})?-\d{3})\b", t))) for f, t in text.items()}
mism_name = [f for f, d in src.items() if d.get("source_system") != os.path.basename(f)[:-5]]
reg_name_mism = [f for f, d in reg.items() if os.path.basename(f) != d["id"].lower() + ".yaml"]
code = {n: dict(landing=os.path.isdir(os.path.join(root, "ingestion/to_landing", n)), bronze=os.path.isdir(os.path.join(root, "ingestion/to_bronze", n)),
                docs=os.path.exists(os.path.join(root, f"docs/sources/{n}.md"))) for n in sysnames}
json.dump(dict(
    register=dict(count=len(reg), fields=fields(reg), filename_id_mismatch=reg_name_mism),
    sources=dict(count=len(src), fields=fields(src), filename_name_mismatch=mism_name,
                 no_register_id_cited=[f for f in src if not cited[f]],
                 cited_id_missing_in_register=sorted({i for v in cited.values() for i in v if i not in ids}),
                 without_to_landing=[n for n, c in code.items() if not c["landing"]],
                 without_to_bronze=[n for n, c in code.items() if not c["bronze"]],
                 without_docs=[n for n, c in code.items() if not c["docs"]],
                 without_schedule=[n for n, d in sysnames.items() if not (d.get("extraction") or {}).get("schedule")]),
), open(out, "w"), indent=1, default=str)
