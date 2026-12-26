#!/usr/bin/env python3
"""Is the as-is specification complete against the code? Text reading only, no AI.
A tracked file counts as named when a requirement's evidence or a "Code paths" table gives its path (braces, * and
folders allowed) or a requirement gives the file name of a singular test. Also lists named paths that do not exist and
requirements without evidence. Usage: spec_coverage.py <clone> [<out dir>]; exit 1 on a finding."""
import fnmatch, glob, os, re, subprocess, sys
os.chdir(sys.argv[1])
tracked = [f for f in subprocess.check_output(["git", "ls-files"], text=True).split("\n") if f and not f.startswith(".spec-engine/")]
folders = {f[:i] for f in tracked for i, c in enumerate(f) if c == "/"}
tests = {os.path.basename(f)[:-4]: f for f in tracked if f.startswith("warehouse/tests/") and f.endswith(".sql")}
def braces(p):
    m = re.search(r"\{([^{}]*)\}", p)
    return [y for x in m[1].split(",") for y in braces(p[:m.start()] + x.strip() + p[m.end():])] if m else [p]
def split(s): return [x.strip() for x in re.split(r",(?![^{]*\})|(?<=\w) and (?=\w+/)", s) if x.strip()]
def match(p):
    p = p.rstrip("/")
    if p in folders: return {f for f in tracked if f.startswith(p + "/")}
    return {f for f in tracked if f == p or fnmatch.fnmatch(f, p.replace("[", "[[]"))}
reqs, covered, dead, bare = {}, set(), set(), []
for f in sorted(glob.glob(".spec-engine/brownfield/*/requirements.md")):
    module, text = f.split("/")[2], open(f, encoding="utf-8").read()
    for m in re.finditer(r"^#{2,3} ([A-Z][A-Z-]*-\d+) .*?`(\w+)`.*?\n(.*?)(?=^#{2,3} |\Z)", text, re.M | re.S):
        reqs[m[1]] = m[2]
        covered |= {tests[t] for t in re.findall(r"`(\w+)`", m[3]) if t in tests}
        ev = re.search(r"^Evidence: (.*?)(?:\n\n|\Z)", m[3], re.M | re.S)
        if not ev and m[2] != "confirmed": bare.append(m[1])
        for p in [b for part in split(ev[1].replace("`", "").replace("\n", " ")) for b in braces(part)] if ev else []:
            n = re.match(r"[\w.\-*]+/[\w./\-*]+", p)
            if n: covered |= match(n[0].rstrip("."))
    for row in re.findall(r"^\| (.*?) \| .*\|$", text, re.M):
        if not re.search(r"[/.]", row) or " " in row and "`" not in row: continue
        for p in [b for cell in re.findall(r"`([^`]+)`", row) or [row] for part in split(cell) for b in braces(part)]:
            hit = match(p)
            covered |= hit
            if not hit: dead.add(f"{module}: {p}")
missing = sorted(set(tracked) - covered)
sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
kinds = {k: sum(v == k for v in reqs.values()) for k in ("observed", "inferred", "confirmed")}
L = ["# Specification coverage (generated, no AI)", "", f"By `.spec-engine/audit/spec_coverage.py` at commit `{sha}`. It proves that files are named, not that statements are true.", "", "| Check | Result |", "|---|---|",
     f"| Requirements | {len(reqs)} ({', '.join(f'{n} {k}' for k, n in kinds.items())}) |",
     f"| Files named by the specification | {len(tracked) - len(missing)} of {len(tracked)} |",
     f"| Named paths that do not exist | {len(dead)} |", f"| Requirements without evidence | {len(bare)} |"]
for title, items in (("Files not named", missing), ("Missing paths", sorted(dead)), ("Without evidence", bare)):
    if items: L += ["", f"## {title}", ""] + [f"- `{x}`" for x in items]
if len(sys.argv) > 2: open(f"{sys.argv[2]}/coverage.md", "w", encoding="utf-8").write("\n".join(L) + "\n")
print("\n".join(L))
sys.exit(bool(missing or dead or bare))
