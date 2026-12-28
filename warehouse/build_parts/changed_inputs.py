"""The text of a program file as the fingerprint reads it."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

import yaml

# Per-source macro files (D34): left out of the shared digest, fingerprinted with the models that use them.
SOURCE_MACROS = "macros/sources"

# Per-source value-range declarations, read by the data tests *_value_range only (no model calls them): left out of
# the shared digest like SOURCE_MACROS, but not given to the models that reach the registration macros, so a new or
# changed bound rebuilds nothing (a test has no build fingerprint; it runs whenever a model it reads is built).
VALUE_RANGES = "macros/value_range"

# The macros that find the per-source macros by name; dbt records no dependency for a macro called that way.
REGISTRATION = "macros/source_registration.sql"

SOURCE_MACRO_PREFIX = "poc_"  # a macro of another name there could replace a dbt macro for every model


def code_text(path: Path) -> bytes:
    """What of a shared file can change what a model writes. SQL and Jinja (.sql): without Jinja comments and SQL
    `--` comments, every run of white space outside quotes as one space; text inside '…' and "…" is kept as it is
    (a value or a Jinja string). YAML: the parsed document (comments and layout drop out, key order stays).
    requirements.txt: the lines without `#` comments and surrounding white space. Anything else, or a file the
    reading does not fit (an unclosed quote or comment, YAML that does not parse), enters as its bytes."""
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw
    if path.suffix == ".sql":
        sql = sql_code(text)
        return raw if sql is None else sql.encode()
    if path.suffix in (".yml", ".yaml"):
        try:
            return json.dumps(yaml.safe_load(text), default=str).encode()
        except yaml.YAMLError:
            return raw
    if path.name == "requirements.txt":
        lines = (re.sub(r"(^|\s)#.*$", "", line).strip() for line in text.splitlines())
        return "\n".join(line for line in lines if line).encode()
    return raw


def without_jinja_comments(text: str) -> str | None:
    """The text as Jinja renders its comments: each {# … #} goes, even inside a SQL string, and so does the white
    space a `-` marker strips ({#- the white space before, -#} the white space after; dbt sets neither trim_blocks
    nor lstrip_blocks). White space that touches a comment stays, so `a{# c #}b` reads `ab` and `a {# c #}b` reads
    `a b`. Tags {{ … }} and {% … %} are copied as they are (a {# inside a Jinja string is no comment). None when a
    tag or a comment is not closed, or for a {% raw %} block, whose text Jinja does not read."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        if text.startswith("{#", i):
            end = text.find("#}", i + 2)
            if end < 0:
                return None
            body = i + 3 if text.startswith("-", i + 2) else i + 2
            if body == i + 3:
                while out and out[-1].isspace():
                    out.pop()
            i = end + 2
            if end - 1 >= body and text[end - 1] == "-":
                while i < n and text[i].isspace():
                    i += 1
            continue
        if text.startswith(("{{", "{%"), i):
            close = "}}" if text[i + 1] == "{" else "%}"
            j, string = i + 2, ""
            while j < n and (string or not text.startswith(close, j)):
                c = text[j]
                j += 2 if string and c == "\\" else 1
                string = ("" if c == string else string) if string else (c if c in "'\"" else "")
            if j >= n:
                return None
            tag = text[i : j + 2]
            if close == "%}" and re.fullmatch(r"\{%[-+]?\s*raw\s*[-+]?%\}", tag):
                return None
            out.extend(tag)
            i = j + 2
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


# sql_code() cases that ops/repo_check.py asserts (`configuration`, sql_code_cases): pairs that render different
# SQL must read differently, and constructs the reading does not follow must read None (the file counts by bytes).
# The first three pairs are the cases of the #3342 review; each pair read the same before this check existed.
SQL_CODE_DIFFER = [
    ("/* don't */ select 'a -- b' as x", "/* don't */ select 'a -- c' as x"),
    ("select a{# c #}b", "select a b"),
    ("select a {#- c -#} b", "select a b"),
    ("select -{# c #}- x\nfrom t", "select - - x\nfrom t"),
    ("select 'a''b' -- x\nfrom t", "select 'a''b' -- y\nfrom u"),
]

SQL_CODE_SAME = [
    ("select a {# c #} b -- note\nfrom t", "select   a b\n\nfrom t -- other note"),
    ("select a{# one #}b", "select a{# two #}b"),
    ("{%- set x = 1 -%}\nselect {{ x }}", "{%- set x = 1 -%} select {{  x  }}"),
]

SQL_CODE_NONE = [
    "/* don't */ select 'a -- b' as x",
    "select E'it\\'s -- b' as x",
    "select e'x' as x",
    "select $$ don't $$ as x",
    "select $t$ x $t$ as x",
    "{% raw %}{{ x }}{% endraw %}",
    "select 'open",
    "select {{ x",
    "select {# open",
]


def escape_string(text: str, at: int) -> bool:
    """The quote at `at` opens an E'…' string: an E or e right before it that is not the end of a longer name."""
    return at >= 1 and text[at - 1] in "eE" and not (at >= 2 and (text[at - 2].isalnum() or text[at - 2] == "_"))


def sql_code(text: str) -> str | None:
    """code_text() of SQL with Jinja, read as Jinja reads it first: without_jinja_comments(); a tag {{ … }} or
    {% … %} stays, with white space runs outside its Jinja strings as one space. The text between the tags is SQL:
    a `--` comment outside SQL quotes goes up to the line break (a tag inside it stays), and white space runs
    outside SQL quotes become one space. None (count the bytes) when a tag, a Jinja comment or a quote is not
    closed, and for SQL whose quotes this reading does not follow: a /* */ comment, a $ outside quotes (dollar
    quoting) and an E'…' string (backslash escapes); an apostrophe in any of them would flip the quote state and
    make a real change read as a comment. Asserted cases: SQL_CODE_DIFFER, SQL_CODE_SAME, SQL_CODE_NONE."""
    uncommented = without_jinja_comments(text)
    if uncommented is None:
        return None
    text = uncommented
    out: list[str] = []
    i, n, quote, comment, space = 0, len(text), "", False, False

    def put(piece: str) -> None:
        nonlocal space
        if space and out and not quote:
            out.append(" ")
        space = False
        out.append(piece)

    while i < n:
        if text.startswith(("{{", "{%"), i):
            close = "}}" if text[i + 1] == "{" else "%}"
            tag, j, string, gap = [text[i : i + 2]], i + 2, "", False
            while j < n and (string or not text.startswith(close, j)):
                c = text[j]
                if string:
                    tag.append(text[j : j + 2] if c == "\\" else c)
                    j += 2 if c == "\\" else 1
                    string = "" if c == string else string
                    continue
                if c.isspace():
                    gap, j = True, j + 1
                    continue
                if gap:
                    tag.append(" ")
                gap = False
                string = c if c in "'\"" else ""
                tag.append(c)
                j += 1
            if j >= n:
                return None
            put("".join(tag) + (" " if gap else "") + close)
            i = j + 2
            continue
        c = text[i]
        i += 1
        if comment:
            if c == "\n":
                comment, space = False, True
        elif quote:
            out.append(c)
            quote = "" if c == quote else quote
        elif c == "-" and text.startswith("-", i):
            comment, i = True, i + 1
        elif (c == "/" and text.startswith("*", i)) or c == "$" or (c == "'" and escape_string(text, i - 1)):
            return None
        elif c.isspace():
            space = True
        else:
            put(c)
            quote = c if c in "'\"" else ""
    return None if quote else "".join(out)


def source_macro_files(meta: dict[str, Any]) -> dict[str, list[str]]:
    """unique_id of a model or seed → the files under SOURCE_MACROS its SQL depends on (project-relative, sorted);
    pure (reads the manifest only).

    A model depends on such a file when it calls a macro defined there, directly or through other project
    macros, and on every such file when it reaches a macro of REGISTRATION, which calls the per-source macros by
    a name built at run time. Calls are taken from dbt (``depends_on.macros`` of the node and of each macro)
    and, because dbt does not record a call inside ``{% if execute %}`` or through ``context[...]``, also from the
    text: a per-source or registration macro whose name occurs as a word in the model's code or in a reached
    macro's code counts as called. A file there that defines a macro without SOURCE_MACRO_PREFIX belongs to
    every model. A file under VALUE_RANGES counts only for a model that calls one of its macros (none should)."""
    project = meta["metadata"]["project_name"]
    macros = {uid: m for uid, m in meta["macros"].items() if m["package_name"] == project}
    files = {uid: Path(m["original_file_path"]).as_posix() for uid, m in macros.items()}
    value_ranges = {uid for uid, f in files.items() if f.startswith(VALUE_RANGES + "/")}
    per_source = {uid for uid, f in files.items() if f.startswith(SOURCE_MACROS + "/")} | value_ranges
    registration = {uid for uid, f in files.items() if f == REGISTRATION}
    every = sorted({files[uid] for uid in per_source - value_ranges})
    loose = {files[uid] for uid in per_source if not macros[uid]["name"].startswith(SOURCE_MACRO_PREFIX)}
    named = {macros[uid]["name"]: uid for uid in per_source | registration}
    word = re.compile(r"\b(" + "|".join(map(re.escape, sorted(named))) + r")\b") if named else None

    def called(recorded: list[str], code: str) -> set[str]:
        found = {uid for uid in recorded if uid in macros}
        return found | ({named[name] for name in word.findall(code or "")} if word else set())

    calls = {
        uid: called(m.get("depends_on", {}).get("macros", []), m.get("macro_sql", "")) for uid, m in macros.items()
    }

    def reached(start: set[str]) -> set[str]:
        """The macros and every project macro they call, at any depth."""
        seen, queue = set(start), list(start)
        while queue:
            for callee in calls[queue.pop()] - seen:
                seen.add(callee)
                queue.append(callee)
        return seen

    out = {}
    for uid, node in meta["nodes"].items():
        if node.get("resource_type") not in ("model", "seed"):
            continue
        used = reached(called(node.get("depends_on", {}).get("macros", []), node.get("raw_code", "")))
        if used & registration:
            out[uid] = every
        else:
            out[uid] = sorted({files[m] for m in used & per_source} | loose)
    return out


def relation(node: dict[str, Any]) -> tuple[str, str]:
    """(namespace, table) of a model or source node."""
    if node.get("resource_type") == "source":
        return node["schema"], node.get("identifier") or node["name"]
    return node["schema"], node.get("alias") or node["name"]
