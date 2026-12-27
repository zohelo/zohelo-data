"""Scenario check of PUBL-003: one run is one set.

Written by the architect before the code, with the names of .assembly/agreed/warehouse/publish_parts/set.py: copy that
file as it stands and fill in its functions. What is settled here:

- warehouse/publish_parts/steps.yaml is
      publish.set: {run: "warehouse.publish_parts.set:main", after: gold.publish}
  and this line stays the last one of the file.
- 06_published/v3/ is a folder of the storage STORAGE_LAKEHOUSE_BUCKET_NAME; the client is that of ingestion.common.r2.
- add() writes the file every time, also when it is there already, so that its date is new.
- main() writes set.json as its last file and checks it against warehouse/published/schemas/v3/set.schema.json first.
  After that it removes files below 06_published/v3/ that the new list does not name: one in "left" when its "since" is
  more than HOURS old, any other when its LastModified is more than HOURS old. A file that was in the list before and is
  not in the new one goes to "left" with the time of this run; a file that comes back leaves "left"; what is removed
  leaves it too.
- After main() the next run of the same process begins empty.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import importlib
import json
from pathlib import Path
from typing import Any
from unittest import mock

import jsonschema
import yaml

from ops.proof.bucket import Bucket, bucket
from ops.proof.cases import Cases
from ops.proof.parts import step
from ops.proof.publishing import Publishing, rules, value

PROVES = ["warehouse/publish_parts/set.py", "warehouse/publish_parts/steps.yaml", "warehouse/published/schemas/v3/*"]
ROOT = Path(__file__).resolve().parents[3]
STEPS = "warehouse/publish_parts/steps.yaml"
FOLDER = "06_published/v3/"
LIST = f"{FOLDER}set.json"
START = datetime(2026, 12, 27, 6, tzinfo=UTC)


class Time:
    """The clock of the program and of the storage."""

    def __init__(self, files: Bucket) -> None:
        self.hours, self.files = 0.0, files
        files.clock = self.now

    def now(self) -> datetime:
        """The time in the sample."""
        return START + timedelta(hours=self.hours)


def program() -> Any:
    """The program."""
    return importlib.import_module("warehouse.publish_parts.set")


def with_time(proof: Callable[[Bucket, Time], Any]) -> Any:
    """Runs a proof in an empty storage with its own clock and a program that has not run yet."""
    importlib.reload(program())
    with bucket() as files:
        time = Time(files)
        with mock.patch.object(program(), "now", time.now):
            return proof(files, time)


def write(mark: str, count: int = 40, ends: bool = True, stops_at: int | None = None) -> int:
    """One run: files whose content holds the mark, then the last step."""
    try:
        with program().part("kpi") as add:
            for number in range(count):
                if number == stops_at:
                    raise RuntimeError("the storage does not answer")
                add(f"kpi/k{number}.json", f"{mark} {number}".encode())
    except RuntimeError:
        pass
    return program().main() if ends else 0


def listed(files: Bucket) -> dict[str, Any]:
    """The list as a reader gets it."""
    return dict(json.loads(files.body("lake", LIST)))


def there(files: Bucket, names: list[str]) -> str:
    """How many of the files are still there."""
    found = sum(FOLDER + name in files.keys("lake") for name in names)
    return "all there" if found == len(names) else "removed" if not found else f"{found} of {len(names)} there"


def names(files: Bucket) -> list[str]:
    """The names in the list now."""
    return [entry["name"] for entry in listed(files)["files"]]


def forty(files: Bucket, _: Time) -> str:
    """The list of a run with 40 files; it is written last and every entry is right."""
    order: list[str] = []
    put = files.put_object

    def noted(**given: Any) -> Any:
        order.append(given["Key"])
        return put(**given)

    with mock.patch.object(files, "put_object", noted):
        ended = write("a")
    found = listed(files)
    schema = json.loads((ROOT / "warehouse/published/schemas/v3/set.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(found, schema)
    wrong = []
    for entry in found["files"]:
        body = files.body("lake", FOLDER + entry["name"])
        digest = sha256(body).hexdigest()
        stem, ending = entry["file"].rsplit(".", 1)
        right = {"bytes": len(body), "sha256": digest, "name": f"{stem}.{digest[:16]}.{ending}"}
        if {key: entry[key] for key in right} != right:
            wrong.append(entry)
    if ended or order[-1] != LIST or order.count(LIST) != 1 or wrong or found["made"] != "2026-12-27T06:00:00Z":
        return f"ended with {ended}, last {order[-1]}, wrong {wrong[:2]}, made {found['made']}"
    return f"set.json with {len({entry['file'] for entry in found['files']})} entries"


def refuses(change: Callable[[dict[str, Any]], Any]) -> str:
    """Does the schema notice a list with this change?"""
    schema = json.loads((ROOT / "warehouse/published/schemas/v3/set.schema.json").read_text(encoding="utf-8"))
    entry = {"file": "a.json", "name": "a.2c26b46b68ffc68f.json", "bytes": 3, "sha256": "2c26b46b68ffc68f" * 4}
    good = {"version": 3, "made": "2026-12-27T06:00:00Z", "files": [entry], "left": []}
    jsonschema.validate(good, schema)
    change(good)
    try:
        jsonschema.validate(good, schema)
    except jsonschema.ValidationError:
        return "refused"
    return "taken"


def stopped(files: Bucket, time: Time) -> str:
    """The second run stops after 20 of 40 files; a third one is good again."""
    write("a")
    before = files.body("lake", LIST)
    time.hours = 1
    ended = write("b", stops_at=20)
    after = files.body("lake", LIST)
    text = "old set" if after == before and there(files, names(files)) == "all there" else "another set"
    new = sum(files.body("lake", FOLDER + name).startswith(b"b") for name in names(files))
    again = write("c")
    return f"{text}, {new} new files, ended with {ended}, then {again} with {len(names(files))} files"


def killed(files: Bucket, time: Time) -> str:
    """The second run is cut off before its last step."""
    write("a")
    before = files.body("lake", LIST)
    time.hours = 1
    write("b", ends=False)
    return "old set" if files.body("lake", LIST) == before else "another set"


def reader(hours: float) -> Callable[[Bucket, Time], str]:
    """A list that was read one minute before a new run; its files so many hours after that run."""

    def proof(files: Bucket, time: Time) -> str:
        write("a", 3)
        old = names(files)
        time.hours = 1 / 60
        write("b", 3)
        time.hours += hours
        write("c", 3)
        return there(files, old)

    return proof


def long_unchanged(files: Bucket, time: Time) -> str:
    """Files that were the same for 30 days and left the list 23 hours ago, then 25 hours ago."""
    write("a", 3)
    old = names(files)
    time.hours = 720
    write("b", 3)
    time.hours += 23
    write("b", 3)
    early = there(files, old)
    time.hours += 2
    write("b", 3)
    return f"{early}, then {there(files, old)}, {len(listed(files)['left'])} left"


def came_back(files: Bucket, time: Time) -> str:
    """Files that left the list and are in it again 25 hours later."""
    write("a", 3)
    old = names(files)
    time.hours = 1
    write("b", 3)
    time.hours = 26
    write("a", 3)
    time.hours = 27
    write("a", 3)
    return f"{there(files, old)}, {len(listed(files)['left'])} left"


def never_named(hours: float) -> Callable[[Bucket, Time], str]:
    """Files of a run that was cut off, so many hours later; a file of another folder is not touched."""

    def proof(files: Bucket, time: Time) -> str:
        files.put("lake", "06_published/v1/status.json")
        write("b", 3, ends=False)
        cut = [key.removeprefix(FOLDER) for key in files.keys("lake", FOLDER)]
        importlib.reload(program())
        program().now = time.now
        time.hours = hours
        write("a", 3)
        kept = "06_published/v1/status.json" in files.keys("lake")
        return there(files, cut) if kept and there(files, names(files)) == "all there" else "a wrong file was removed"

    return proof


def answers(files: Bucket, _: Time) -> list[Any]:
    """What add(), read() and current() answer, and what the caller sees when its own part breaks off."""
    found: list[Any] = [program().read("a.json"), program().current()["files"]]
    with program().part("kpi") as add:
        found.append(add("a.json", b"foo"))
    program().main()
    found += [program().read("a.json"), program().read("b.json")]
    try:
        with program().part("kpi"):
            raise RuntimeError("no answer")
    except RuntimeError as fault:
        found.append(str(fault))
    return found


def silent(files: Bucket, _: Time) -> str:
    """The storage refuses to read the list: that is no empty list, so nothing is written."""
    write("a", 3)
    before = files.body("lake", LIST)
    fault = files.exceptions.ClientError({"Error": {"Code": "InternalError"}}, "GetObject")
    get = files.get_object

    def refused(**given: Any) -> Any:
        if given["Key"] == LIST:
            raise fault
        return get(**given)

    try:
        with mock.patch.object(files, "get_object", refused):
            ended = str(write("b", 3))
    except files.exceptions.ClientError:
        ended = "an error"
    return f"{'old set' if files.body('lake', LIST) == before else 'another set'}, {ended}"


def pipeline() -> str:
    """The step gold.publish alone, started by run.py; the run has one file of the third form."""
    importlib.reload(program())
    with rules(), Publishing([value("unemployment_rate", "eurostat:UNE_RT_A:PC_ACT", "PL", "2025", 3.1)]) as run:
        with program().part("kpi") as add:
            add("kpi/births.json", b"{}")
        ended = run.start()
        found = run.in_set("kpi/births.json")
        return "v3/set.json, all files found" if (ended, found) == (0, "named in v3/set.json") else f"{ended}, {found}"


def last_line() -> str:
    """The name of the last step in the file."""
    return str(list(yaml.safe_load((ROOT / STEPS).read_text(encoding="utf-8")))[-1])


def main() -> int:
    """All cases."""
    cases = Cases()
    one, two, three, four, five = (f"S-PUBL-003-{number}" for number in range(1, 6))
    cases.same(one, "40 files", found=lambda: with_time(forty), expected="set.json with 40 entries")
    cases.same(
        one,
        "the name is made from the content",
        found=lambda: program().name("kpi/births.json", b"foo"),
        expected="kpi/births.2c26b46b68ffc68f.json",
    )
    for field in ("name", "bytes", "sha256"):
        cases.same(
            one,
            f"an entry without {field}",
            found=lambda field=field: refuses(lambda held: held["files"][0].pop(field)),
            expected="refused",
        )
    cases.same(
        two,
        "20 of 40",
        found=lambda: with_time(stopped),
        expected="old set, 0 new files, ended with 1, then 0 with 40 files",
    )
    cases.same(two, "the list cannot be read", found=lambda: with_time(silent), expected="old set, an error")
    cases.same(
        one,
        "the answers",
        found=lambda: with_time(answers),
        expected=[None, [], FOLDER + "a.2c26b46b68ffc68f.json", b"foo", None, "no answer"],
    )
    cases.same(two, "cut off before the last step", found=lambda: with_time(killed), expected="old set")
    cases.same(three, "23 hours later", found=lambda: with_time(reader(23)), expected="all there")
    cases.same(
        three,
        "unchanged for 30 days, then left",
        found=lambda: with_time(long_unchanged),
        expected="all there, then removed, 0 left",
    )
    cases.same(three, "left and came back", found=lambda: with_time(came_back), expected="all there, 3 left")
    cases.same(four, "25 hours", found=lambda: with_time(reader(25)), expected="removed")
    cases.same(four, "never named, 25 hours", found=lambda: with_time(never_named(25)), expected="removed")
    cases.same(four, "never named, 23 hours", found=lambda: with_time(never_named(23)), expected="all there")
    cases.same(five, "run.py, gold.publish", found=pipeline, expected="v3/set.json, all files found")
    cases.same(
        five,
        "the line of the step",
        found=lambda: step(STEPS, "publish.set"),
        expected="warehouse.publish_parts.set:main, after: gold.publish",
    )
    cases.same(five, "it is the last line", found=last_line, expected="publish.set")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
