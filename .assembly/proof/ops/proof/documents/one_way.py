"""Scenario check of DOCS-005: one document says how work is done, and no rule is lost with the old ones.

Written by the architect before the change. The texts of AGENTS.md, README.md and docs/flow.md are prepared; the coder
removes the old files and changes .gitignore: .claude/ is ignored as a whole, because the agents in it are removed.

The list RULES below holds every rule that stood only in a removed document: the words under which it now stands in
AGENTS.md or docs/quality.md, or the reason why it is given up. The old texts stay in the history of Git.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess

from ops.proof.cases import Cases

PROVES = [".gitignore", "docs/flow.md", "AGENTS.md", "README.md"]
ROOT = Path(__file__).resolve().parents[3]
REMOVED = {
    "team": "docs/team.md",
    "playbook": "docs/playbook.md",
    "standards": "docs/standards",
    "poc": "docs/gold-poc.md",
    "project": "ops/project.py",
    "notes": "ops/release_notes.py",
    "agents": ".claude/agents",
}
LEFT_OUT = {"node_modules", "target", "dbt_packages", "dist"}


def files(pattern: str) -> list[Path]:
    """Files of the repository outside folders that begin with a dot."""
    found = (path.relative_to(ROOT) for path in ROOT.rglob(pattern))
    return sorted(
        path for path in found if not any(part.startswith(".") or part in LEFT_OUT for part in path.parts[:-1])
    )


def broken() -> str:
    """Links between documents that lead to no file."""
    found = []
    for name in files("*.md"):
        for link in re.findall(r"\]\(<?([^)#\s>]+)", (ROOT / name).read_text(encoding="utf-8")):
            if not re.match(r"[a-z]+:", link) and not (ROOT / name.parent / link).exists():
                found.append(f"{name} to {link}")
    return f"{len(found)} broken" + "".join(f", {text}" for text in found)


def named() -> list[str]:
    """Places that name a removed document in words. The decisions keep the words of their time."""
    old = re.compile(r"docs/(?:team\.md|playbook\.md|standards\b|gold-poc\.md)|\bplaybook\.md|\.claude/agents")
    found = []
    for name in [*files("*.md"), *files("*.py"), *files("*.yml"), *files("*.yaml"), *files("*.sql")]:
        if name.as_posix() in ("docs/decisions.md", "ops/repo_check.py") or name.parts[:2] == ("ops", "proof"):
            continue
        found += [f"{name}: {word}" for word in sorted(set(old.findall((ROOT / name).read_text(encoding="utf-8"))))]
    return found


def flow() -> str:
    """The length of docs/flow.md, and what it lacks or still has."""
    text = (ROOT / "docs/flow.md").read_text(encoding="utf-8")
    needed = ("approved", "issue", "check", "coder", "merge:check", "Production", "alert", "owner")
    lost = [f"nothing about {word}" for word in needed if word not in text]
    old = re.findall(r"\b(?:orchestrator|sprints?|stations?|Opus|Fable|Sonnet|Haiku)\b", text, re.IGNORECASE)
    length = "100 lines or fewer" if len(text.splitlines()) <= 100 else f"{len(text.splitlines())} lines"
    return ", ".join([length, *lost, *sorted({f"still {word}" for word in old})])


def ignored(name: str) -> bool:
    """Whether Git leaves out a file with this name."""
    done = subprocess.run(["git", "check-ignore", "-q", "--no-index", name], cwd=ROOT, check=False)
    return done.returncode == 0


def main() -> int:
    """All scenarios of DOCS-005."""
    cases = Cases()
    first = "S-DOCS-005-1"
    second = "S-DOCS-005-2"
    cases.same(first, "links", found=broken, expected="0 broken")
    cases.same(first, "names in words", found=named, expected=[])
    still = [name for name in REMOVED.values() if (ROOT / name).exists()]
    cases.same(first, "the old files are removed", found=still, expected=[])
    cases.same(first, "agents on a machine stay there", found=lambda: ignored(".claude/agents/a.md"), expected=True)
    cases.same(second, "length", found=flow, expected="100 lines or fewer")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
