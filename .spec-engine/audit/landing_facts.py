#!/usr/bin/env python3
"""Facts about the Landing extractors, per declared source. Static reading of the code (AST + text), no AI.
Usage: landing_facts.py <zohelo-data clone> <out.json>"""
import ast, glob, json, os, re, sys, yaml, collections
root, out = sys.argv[1], sys.argv[2]
def read(p): return open(p, encoding="utf-8").read()
S = {os.path.basename(f)[:-5]: yaml.safe_load(read(f)) for f in sorted(glob.glob(os.path.join(root, "ingestion/sources/*.yaml")))}
def pkg_files(n): return sorted(glob.glob(os.path.join(root, f"ingestion/to_landing/{n}/**/*.py"), recursive=True)) or sorted(glob.glob(os.path.join(root, f"ingestion/to_landing/{n}.py")))
FAMILY = {"ingestion.common.gus_publications", "ingestion.common.report_lists", "ingestion.common.landing_write"}
def closure(files):
    """The package's files plus the to_landing modules they import (shared patterns, borrowed extractors)."""
    seen, todo = set(), list(files)
    while todo:
        f = todo.pop()
        if f in seen or not os.path.exists(f): continue
        seen.add(f)
        for node in ast.walk(ast.parse(read(f))):
            mods = []
            if isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
            elif isinstance(node, ast.Import): mods = [a.name for a in node.names]
            for m in mods:
                if m.startswith("ingestion.to_landing.") or m in FAMILY:
                    p = os.path.join(root, *m.split("."))
                    todo += [x for x in (p + ".py", os.path.join(p, "__init__.py")) if os.path.exists(x)]
    return sorted(seen)
def http_without_timeout(files):
    bad = []
    for f in files:
        for node in ast.walk(ast.parse(read(f))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("get", "post", "head", "request", "urlopen"):
                base = ast.unparse(node.func.value)
                if not re.search(r"(requests|session|urllib\.request)$", base, re.I): continue
                kw = [k.arg for k in node.keywords]
                if "timeout" not in kw and None not in kw: bad.append(f"{os.path.relpath(f, root)}:{node.lineno}")
    return bad
rows = {}
for name, cfg in S.items():
    own = pkg_files(name)
    kind = (cfg.get("extraction") or {}).get("kind")
    files = closure(own + ([os.path.join(root, "ingestion/to_landing/patterns/bulk_file.py")] if kind == "bulk_file" else []))
    text = "\n".join(read(f) for f in files)
    rows[name] = dict(
        kind=kind or "own", own_files=len(own), own_loc=sum(read(f).count("\n") for f in own), files_read=[os.path.relpath(f, root) for f in files],
        activities=[a for a in cfg.get("activities") or [] if a.startswith("landing.") and a != "landing.archive"],
        user_agent=bool(re.search(r"USER_AGENT|User-Agent", text)),
        retry=bool(re.search(r"retr(y|ies)|backoff", text, re.I)),
        receipts="receipt" in text,
        sha256="sha256" in text,
        put_new=bool(re.search(r"\bput_new\b", text)),
        raw_put=bool(re.search(r"\.(put_object|upload_file|upload_fileobj|create_multipart_upload)\(", text)),
        head_check="head_object" in text,
        robots="robots" in text.lower(),
        robots_parser="RobotFileParser" in text or "robotparser" in text,
        browser="playwright" in text,
        secrets=sorted(set(re.findall(r"SOURCE_[A-Z0-9_]+", text))),
        no_timeout=http_without_timeout(files),
        verify_off=[os.path.relpath(f, root) for f in files if re.search(r"verify\s*=\s*False|CERT_NONE|_create_unverified_context", read(f))],
    )
json.dump(rows, open(out, "w"), indent=1)
c = collections.Counter()
for r in rows.values():
    for k in ("user_agent", "retry", "receipts", "sha256", "put_new", "raw_put", "head_check", "robots", "robots_parser", "browser"): c[k] += r[k]
    c["own"] += r["kind"] == "own"; c["no_code"] += not r["files_read"]; c["secrets"] += bool(r["secrets"]); c["no_timeout"] += bool(r["no_timeout"]); c["verify_off"] += bool(r["verify_off"])
    c["no_verify_activity"] += "landing.verify" not in r["activities"]; c["no_inspect"] += "landing.inspect" not in r["activities"]
print(len(rows), dict(c))
