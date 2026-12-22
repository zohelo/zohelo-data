#!/usr/bin/env python3
"""Which issues cite which paths. Facts only. Usage: issue_refs.py <owner/repo> <regex> <out.json>"""
import json, re, subprocess, sys
repo, rx, out = sys.argv[1], re.compile(sys.argv[2]), sys.argv[3]
hits, seen, page = [], 0, 1
while True:
    data = json.loads(subprocess.check_output(["gh", "api", f"repos/{repo}/issues?state=all&per_page=100&page={page}"]))
    if not data: break
    for i in data:
        if "pull_request" in i: continue
        seen += 1
        m = sorted(set(rx.findall(i.get("body") or "")))
        if m: hits.append(dict(number=i["number"], state=i["state"], title=i["title"], paths=m[:20]))
    page += 1
json.dump(dict(issues_scanned=seen, matching=hits), open(out, "w"), indent=1)
print(seen, len(hits), sum(h["state"] == "open" for h in hits))
