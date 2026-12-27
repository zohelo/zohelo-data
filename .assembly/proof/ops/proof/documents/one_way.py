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
KEPT = [
    ("playbook", "Read the publisher's own documentation first"),
    ("playbook", "by a browser session needs an owner decision for each source"),
    ("playbook", "Never claim a licence the source does not state"),
    ("playbook", "A technical problem is no reason to park a source"),
    ("playbook", "The unit of work is the publisher's own unit"),
    ("playbook", "The receipt is written after the file"),
    ("playbook", "Bronze holds one row per record of the source"),
    ("playbook", "refuses the file with a reason; it is never guessed"),
    ("playbook", "Try the largest real file before the first full load"),
    ("playbook", "A second run of the same step writes nothing new"),
    ("playbook", "Silver keeps the source's codes as published"),
    ("playbook", "A value that fits no rule is reported"),
    ("playbook", "Update no faster than the publisher does"),
    ("playbook", "Compare the newest value of a new KPI with the publisher's own page"),
    ("playbook", "A source is done when its first full load is complete"),
    ("standards", "Change only what the issue asks for, and format only files that the change touches"),
    ("team", "Never force-push; bring a branch up to date by merging `main` into it"),
    ("team", "do not improvise around it"),
    ("team", "A refusal by a permission or a safety rule is reported, never worked around"),
    ("agents", "A claim without a run behind it is a finding"),
    ("agents", "A review reads the change itself, not its summary"),
    ("agents", "Silent success on an empty input"),
    ("standards", "(WCAG 2.2 AA), in Polish and English"),
    ("standards", "names its unit, its source and its period"),
]
GIVEN_UP = [
    ("team", "work in sprints of five hours with one goal each", "the assembly line has no sprints"),
    ("team", "members with roles, numbers and their own part of the backlog", "the line gives out the issues"),
    ("team", "members start each other, schedules are the safety net", "the line starts itself"),
    ("team", "at most 10 reviews in one run of the architect", "scripts judge every change"),
    ("team", "only the architect merges", "a green change merges by itself (owner, 27 Dec 2026)"),
    ("team", "a retrospective every night with at most 3 changes", "a mistake that returns becomes a script's rule"),
    ("team", "a release document at the end of every sprint", "no sprints; the history of Git shows the changes"),
    ("team", "every summary names the skills that were used", "scripts judge the result, not the way to it"),
    ("standards", "a file of standards for every role with at most 12 lessons", "the roles are gone"),
    ("standards", "each role has a list to go through at the start and the end", "the roles are gone"),
    (
        "playbook",
        "every source needs a review by the agent data-quality-reviewer",
        "the checks of the parts replace it",
    ),
    ("playbook", "a source is built by project agents, station by station", "the issues of the backlog replace it"),
    ("poc", "the list of blocks that are loaded as samples", "every block of a source is loaded (D35)"),
    ("project", "the owner's comments become the status of the board", "the issues of the backlog show the state"),
    ("notes", "a release of the platform every Monday", "nobody read it; every merge is a release"),
    ("agents", "each agent has its own model and tools", "the settings of the line hold the coders and their order"),
]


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


def placed() -> str:
    """The rules of the removed documents that have a place or a reason."""
    text = " ".join(" ".join((ROOT / name).read_text().split()) for name in ("AGENTS.md", "docs/quality.md"))
    lost = [words for _, words in KEPT if words not in text]
    lost += [rule for _, rule, reason in GIVEN_UP if len(reason.split()) < 4]
    count = len(KEPT) + len(GIVEN_UP) - len(lost)
    return f"{count} placed" + "".join(f", not: {words}" for words in lost)


def ignored(name: str) -> bool:
    """Whether Git leaves out a file with this name."""
    done = subprocess.run(["git", "check-ignore", "-q", "--no-index", name], cwd=ROOT, check=False)
    return done.returncode == 0


def main() -> int:
    """All scenarios of DOCS-005."""
    cases = Cases()
    first, second, third = "S-DOCS-005-1", "S-DOCS-005-2", "S-DOCS-005-3"
    cases.same(first, "links", found=broken, expected="0 broken")
    cases.same(first, "names in words", found=named, expected=[])
    still = [name for name in REMOVED.values() if (ROOT / name).exists()]
    cases.same(first, "the old files are removed", found=still, expected=[])
    cases.same(first, "agents on a machine stay there", found=lambda: ignored(".claude/agents/a.md"), expected=True)
    cases.same(second, "length", found=flow, expected="100 lines or fewer")
    cases.same(third, "rules before: 40", found=placed, expected="40 placed")
    documents = {rule[0] for rule in [*KEPT, *GIVEN_UP]}
    cases.same(third, "every removed file was read for rules", found=sorted(documents), expected=sorted(REMOVED))
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
