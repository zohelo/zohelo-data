"""Kit files of made-up numbers and the pages of the ready analyses, for the proofs of the research kit.

with folder() as here:                                    a new folder, which is the present one in the block
    save("kit.zip", monthly([1.0, 2.0, 3.0]))             a kit file as the portal saves it
    printed(trend.main, "kit.zip", "wages")               "rises by 1.0 a month", what the program printed
refused(trend.sentence, values)                           "refused: 36 needed"
page("trend")                                             "5 parts" when docs/research-kit/trend.md has all of them
lines(svg), bands(svg)                                    how many lines and areas a picture has
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
import contextlib
import io
from pathlib import Path
import re
import tempfile
from typing import Any
import zipfile

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PARTS = ("Question", "Method", "Data", "Limits", "Result")
BOOK = ("name", "label", "unit", "source", "terms", "load date", "codes", "share missing")


@contextlib.contextmanager
def folder() -> Iterator[Path]:
    """A new folder as the present one."""
    with tempfile.TemporaryDirectory() as name, contextlib.chdir(name):
        yield Path(name)


def months(numbers: Sequence[float], start: str = "2015-01-01", often: str = "MS") -> pd.Series:
    """The numbers by month, or by quarter with often="QS"."""
    return pd.Series([float(n) for n in numbers], index=pd.date_range(start, periods=len(numbers), freq=often))


def label(day: pd.Timestamp, often: str) -> str:
    """A period as a kit file writes it."""
    return {"QS": f"{day.year}-Q{day.quarter}", "MS": f"{day:%Y-%m}"}.get(often, str(day.year))


def table(columns: dict[str, pd.Series], area: str = "PL", often: str = "MS") -> pd.DataFrame:
    """One row per period with a column per variable."""
    frame = pd.DataFrame(columns)
    texts = [label(day, often) for day in frame.index]
    return frame.reset_index(drop=True).assign(area=area, period=texts)[["area", "period", *columns]]


def save(name: str, frame: pd.DataFrame, book: Sequence[str] = BOOK) -> None:
    """A kit file with its codebook; `book` names the columns of the codebook."""
    facts = dict(zip(BOOK, ("", "Label", "percent", "GUS", "free", "2026-12-27", "", "0"), strict=True))
    entries = pd.DataFrame([facts | {"name": column} for column in frame.columns])[list(book)]
    with zipfile.ZipFile(name, "w") as file:
        file.writestr("table.csv", frame.to_csv(index=False))
        file.writestr("codebook.csv", entries.to_csv(index=False))
        file.writestr("codes.csv", "area,period,column,code\n")
        file.writestr("citation.txt", "made-up numbers")
        file.writestr("datapackage.json", "{}")


def printed(main: Callable[[list[str]], int], *arguments: str) -> str:
    """What a program prints, in one line; a failure without words is named."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(arguments))
    text = " ".join(out.getvalue().split())
    return text if bool(code) == text.startswith("refused: ") else f"ended with {code}: {text}"


def refused(ask: Callable[..., Any], *given: Any) -> str:
    """The reason why a function refuses."""
    try:
        return f"not refused: {ask(*given)}"
    except ValueError as error:
        return f"refused: {error}"


def section(name: str, part: str) -> str:
    """The text under a heading of docs/research-kit/<name>.md."""
    text = (ROOT / "docs" / "research-kit" / f"{name}.md").read_text(encoding="utf-8")
    found = re.search(rf"^## {part}\n(.+?)(?=^## |\Z)", text, re.M | re.S)
    return found[1].strip() if found else ""


def page(name: str, parts: Sequence[str] = PARTS) -> str:
    """How many of the parts the page of an analysis has; the result is one sentence."""
    empty = [part for part in parts if len(section(name, part)) < 20]
    if empty:
        return f"without {', '.join(empty)}"
    if "Result" in parts and len(re.findall(r"[.!?](?=\s|$)", section(name, "Result"))) != 1:
        return "the result is not one sentence"
    return f"{len(parts)} parts"


def lines(svg: str) -> int:
    """The lines of a picture that have at least two points."""
    return sum(1 for points in re.findall(r'<polyline[^>]*points="([^"]+)"', svg) if len(points.split()) > 1)


def bands(svg: str) -> int:
    """The areas of a picture that have a height."""
    return sum(
        1
        for points in re.findall(r'<polygon[^>]*points="([^"]+)"', svg)
        if len({point.split(",")[-1] for point in points.split()}) > 1
    )
