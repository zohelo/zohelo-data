"""What a run says when a publisher's page lists no file of the source.

``failure`` gives the one line a run prints before it fails: the address and the answer of a page without any link to
a file, or the names of the files it lists (up to 20, the rest counted). bulk_file.page_links uses it when no link of
the page matches the declared pattern.
"""

from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit

FILE_ENDINGS = (".xlsx", ".xls", ".csv", ".zip", ".pdf")  # the end of a link's last part that names a file
SHOWN = 20  # names a failure lists; the rest are only counted
LINK = re.compile(r"""<a\s[^>]*?href=["']([^"']+)["']""", re.IGNORECASE)


def name_of(href: str) -> str:
    """The file name a link ends with, decoded (%20 is a space)."""
    return unquote(urlsplit(href).path.rsplit("/", 1)[-1])


def failure(page: str, status: int, html: str) -> str:
    """The line a run prints when the page lists no file of the source: its address, its answer and its links."""
    hrefs = LINK.findall(html)
    files = [name for name in (name_of(href) for href in hrefs) if name.endswith(FILE_ENDINGS)]
    if not files:
        return f"failed: {page} answered {status}, {len(hrefs)} links"
    rest = len(files) - SHOWN
    more = f" and {rest} more" if rest > 0 else ""
    return f"failed: {len(files)} files, none known: {', '.join(files[:SHOWN])}{more}"
