"""Stands in for Google Drive: files in memory behind the addresses that the real service has.

    from ops.proof.google_drive import GoogleDrive

    with GoogleDrive() as google:                 every request of the library `requests` to googleapis.com is answered
        google.fail(503, piece=3, kept=0)         the third piece of an upload is refused; so many bytes of it arrived
        google.names()                            the files outside the bin, without the folders
        google.trash("a.tar"), google.change("a.tar", 100), google.body("a.tar")

Requests to other addresses go where they went before, so it can stand inside `with GitHub():`. `google.send` can also
be given to a program as its function for requests. Like the real service it gives "size" as a text, shows the bin
unless "trashed = false" is asked, sends only id, name, mimeType and kind unless "fields" names more, and cuts lists
into pages.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from hashlib import sha256
import json
import re
from typing import Any
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import requests

FOLDER = "application/vnd.google-apps.folder"
SETTINGS = {
    "SECOND_COPY_CLIENT_ID": "made-up-client",
    "SECOND_COPY_CLIENT_SECRET": "made-up-secret",
    "SECOND_COPY_REFRESH_TOKEN": "made-up-refresh",
}
PIECE = 256 * 1024  # every piece but the last is a multiple of this
USUAL = ("id", "name", "mimeType", "kind")


class GoogleDrive(AbstractContextManager["GoogleDrive"]):
    """`held` are the files by their id; `asked` holds method, path and headers of every request, in order."""

    def __init__(self, limit: int | None = 5_000_000_000_000, usage: int = 0, page: int = 100) -> None:
        self.held: dict[str, dict[str, Any]] = {}
        self.asked: list[tuple[str, str, dict[str, str]]] = []
        self.limit, self.usage, self.page = limit, usage, page
        self.refused = ""  # the word with which Google refuses a new pass, such as "invalid_grant"
        self.wrong: set[str] = set()  # names of files that are stored with another content
        self.passes = 0
        self._uploads: dict[str, dict[str, Any]] = {}
        self._pieces = 0
        self._faults: list[dict[str, Any]] = []
        self._before: Any = None
        self._patch: Any = None

    def __enter__(self) -> GoogleDrive:
        self._before = requests.sessions.Session.request

        def request(session: Any, method: str, url: str, *args: Any, **more: Any) -> Any:
            if str(urlsplit(url).hostname).endswith("googleapis.com"):
                return self.send(method, url, *args, **more)
            return self._before(session, method, url, *args, **more)

        self._patch = mock.patch.object(requests.sessions.Session, "request", request)
        self._patch.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._patch.stop()

    # ------------------------------------------------------------------ what a proof uses

    def names(self) -> list[str]:
        """The names of the files outside the bin, without folders."""
        files = [item for item in self.held.values() if item["mimeType"] != FOLDER]
        return sorted(item["name"] for item in files if not self._gone(item))

    def folders(self) -> int:
        """How many folders lie outside the bin."""
        return sum(item["mimeType"] == FOLDER and not item["trashed"] for item in self.held.values())

    def find(self, name: str) -> dict[str, Any]:
        """The file or folder of this name outside the bin."""
        [found] = [item for item in self.held.values() if item["name"] == name and not self._gone(item)]
        return found

    def body(self, name: str) -> bytes:
        """The content of a file."""
        return bytes(self.find(name)["body"])

    def trash(self, name: str) -> None:
        """The owner moves a file or a folder to the bin."""
        self.find(name)["trashed"] = True

    def change(self, name: str, place: int) -> None:
        """One byte of a file is another one."""
        body = bytearray(self.body(name))
        body[place] ^= 1
        self.find(name)["body"] = bytes(body)

    def put(self, name: str, body: bytes = b"x", parent: str = "", kind: str = "application/octet-stream") -> str:
        """A file that is there already; its id."""
        number = f"id-{len(self.held) + 1}"
        self.held[number] = {
            "id": number,
            "name": name,
            "mimeType": kind,
            "kind": "drive#file",
            "parents": [parent or "root"],
            "trashed": False,
            "body": body,
        }
        return number

    def fail(
        self, status: int, times: int = 1, reason: str = "", piece: int = 0, kept: int = 0, word: str = ""
    ) -> None:
        """The next requests get this status. With piece only the PUT of that number since now; `kept` bytes of it have
        arrived, -1 for all. word: only requests whose address holds it."""
        self._pieces = 0
        self._faults.append(
            {"status": status, "times": times, "reason": reason, "piece": piece, "kept": kept, "word": word}
        )

    def end_pass(self) -> None:
        """The hour of the present pass is over."""
        self.passes += 1

    # ------------------------------------------------------------------ the service

    def send(self, method: str, url: str, *_: Any, **more: Any) -> requests.Response:
        """The answer to one request, with the arguments of requests.request."""
        wanted = {name: more[name] for name in ("headers", "params", "data", "json") if name in more}
        asked = requests.Request(method.upper(), url, **wanted).prepare()
        address = urlsplit(str(asked.url))
        body = asked.body.read() if hasattr(asked.body, "read") else asked.body or b""
        body = body.encode() if isinstance(body, str) else body
        words = {name.lower(): value for name, value in asked.headers.items()}
        self.asked.append((str(asked.method), address.path, words))
        if address.hostname == "oauth2.googleapis.com":
            return self._pass(body)
        if words.get("authorization") != f"Bearer made-up-pass-{self.passes}":
            return _answer(401, _fault(401, "authError"))
        ask = {name: values[0] for name, values in parse_qs(address.query).items()}
        upload = asked.method == "PUT" and ask.get("upload_id") in self._uploads
        fault = self._fault(str(asked.url), upload and not words.get("content-range", "").startswith("bytes */"))
        if fault:
            if upload and fault["kept"]:
                self._take(ask["upload_id"], words, body if fault["kept"] < 0 else body[: fault["kept"]], len(body))
            return _answer(fault["status"], _fault(fault["status"], fault["reason"] or "backendError"))
        if upload:
            return self._take(ask["upload_id"], words, body, len(body))
        return self._other(str(asked.method), address.path, ask, body)

    def _other(self, method: str, path: str, ask: dict[str, str], body: bytes) -> requests.Response:
        if (method, path) == ("GET", "/drive/v3/about"):
            quota = {"usage": str(self.usage), **({} if self.limit is None else {"limit": str(self.limit)})}
            if "storageQuota" not in ask.get("fields", ""):
                return _answer(400, _fault(400, "required"))
            return _answer(200, {"storageQuota": quota})
        if (method, path) == ("GET", "/drive/v3/files"):
            return self._list(ask)
        if (method, path) == ("POST", "/drive/v3/files"):
            about = json.loads(body or b"{}")
            made = self.put(about.get("name", "Untitled"), b"", *about.get("parents", [])[:1], kind=about["mimeType"])
            return _answer(200, _shown(self.held[made], ask.get("fields", "")))
        if (method, path, ask.get("uploadType")) == ("POST", "/upload/drive/v3/files", "resumable"):
            number = f"upload-{len(self._uploads) + 1}"
            about = json.loads(body or b"{}")
            self._uploads[number] = {"about": about, "body": b"", "fields": ask.get("fields", "")}
            place = f"https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&upload_id={number}"
            return _answer(200, {}, {"Location": place})
        found = re.fullmatch(r"/drive/v3/files/([\w-]+)", path)
        if method == "GET" and found and found[1] in self.held:
            item = self.held[found[1]]
            if ask.get("alt") != "media":
                return _answer(200, _shown(item, ask.get("fields", "")))
            return _part(item["body"], self.asked[-1][2].get("range", ""))
        return _answer(404, _fault(404, "notFound"))

    def _pass(self, body: bytes) -> requests.Response:
        given = {name: values[0] for name, values in parse_qs(body.decode()).items()}
        right = {
            "client_id": SETTINGS["SECOND_COPY_CLIENT_ID"],
            "client_secret": SETTINGS["SECOND_COPY_CLIENT_SECRET"],
            "refresh_token": SETTINGS["SECOND_COPY_REFRESH_TOKEN"],
            "grant_type": "refresh_token",
        }
        if self.refused or given != right:
            return _answer(400, {"error": self.refused or "invalid_request", "error_description": "Token has ended."})
        self.passes += 1
        return _answer(200, {"access_token": f"made-up-pass-{self.passes}", "expires_in": 3599, "token_type": "Bearer"})

    def _fault(self, url: str, piece: bool) -> dict[str, Any]:
        self._pieces += piece
        for fault in self._faults:
            if fault["word"] in url and (not fault["piece"] or (piece and fault["piece"] == self._pieces)):
                fault["times"] -= 1
                if not fault["times"]:
                    self._faults.remove(fault)
                return fault
        return {}

    def _take(self, number: str, words: dict[str, str], body: bytes, sent: int) -> requests.Response:
        """One piece of an upload, or the question how much has arrived."""
        upload = self._uploads[number]
        if "file" in upload:
            return _answer(200, _shown(self.held[upload["file"]], upload["fields"]))
        place = re.fullmatch(
            r"bytes (?:(\d+)-(\d+)|\*)/(\d+)", words.get("content-range", f"bytes 0-{sent - 1}/{sent}")
        )
        whole = int(place[3]) if place else 0
        if place and place[1] is not None:
            first, last = int(place[1]), int(place[2])
            odd = sent % PIECE and last + 1 != whole
            if first != len(upload["body"]) or last - first + 1 != sent or odd:
                return _answer(400, _fault(400, "badContent"))
            upload["body"] += body
        if not place:
            return _answer(400, _fault(400, "badContent"))
        there = len(upload["body"])
        if there < whole:
            return _answer(308, None, {"Range": f"bytes=0-{there - 1}"} if there else {})
        about = upload["about"]
        kind = about.get("mimeType", "application/octet-stream")
        upload["file"] = self.put(
            about.get("name", "Untitled"), upload["body"], *about.get("parents", [])[:1], kind=kind
        )
        self.usage += there
        if about.get("name") in self.wrong:
            self.change(about["name"], 0)
        return _answer(200, _shown(self.held[upload["file"]], upload["fields"]))

    def _gone(self, item: dict[str, Any]) -> bool:
        parents = [self.held[parent] for parent in item["parents"] if parent in self.held]
        return item["trashed"] or any(self._gone(parent) for parent in parents)

    def _list(self, ask: dict[str, str]) -> requests.Response:
        found = list(self.held.values())
        for part in filter(None, re.split(r"\s+and\s+", ask.get("q", ""))):
            words = re.fullmatch(r"(name|mimeType|trashed) *(!?=) *'?(.*?)'?|'([^']+)' in parents", part.strip())
            if not words:
                return _answer(400, _fault(400, "invalid"))
            if words[4]:
                found = [item for item in found if words[4] in item["parents"]]
                continue
            same = words[2] == "="
            for item in list(found):
                value = str(self._gone(item)).lower() if words[1] == "trashed" else item[words[1]]
                if (value == words[3]) != same:
                    found.remove(item)
        start = int(ask.get("pageToken", 0))
        end = start + min(self.page, int(ask.get("pageSize", 100)))
        fields = re.search(r"files\(([^)]*)\)", ask.get("fields", ""))
        items = [_shown(item, fields[1] if fields else "") for item in found[start:end]]
        named = not ask.get("fields") or "nextPageToken" in ask["fields"]
        return _answer(200, {"files": items, **({"nextPageToken": str(end)} if end < len(found) and named else {})})


def _shown(item: dict[str, Any], fields: str) -> dict[str, Any]:
    every = {**item, "size": str(len(item["body"])), "sha256Checksum": sha256(item["body"]).hexdigest()}
    del every["body"]
    if item["mimeType"] == FOLDER:
        del every["size"], every["sha256Checksum"]
    wanted = tuple(name.strip() for name in fields.split(",") if name.strip()) or USUAL
    return {name: value for name, value in every.items() if name in wanted or "*" in wanted}


def _part(body: bytes, asked: str) -> requests.Response:
    found = re.fullmatch(r"bytes=(\d+)-(\d*)", asked)
    if not found:
        return _answer(200, body)
    first, last = int(found[1]), int(found[2] or len(body) - 1)
    if first >= len(body):
        return _answer(416, _fault(416, "requestedRangeNotSatisfiable"))
    return _answer(206, body[first : last + 1], {"Content-Range": f"bytes {first}-{last}/{len(body)}"})


def _fault(status: int, reason: str) -> dict[str, Any]:
    return {"error": {"code": status, "message": reason, "errors": [{"reason": reason, "domain": "usageLimits"}]}}


def _answer(status: int, body: Any, headers: dict[str, str] | None = None) -> requests.Response:
    answer = requests.Response()
    answer.status_code = status
    answer.reason = "OK" if status < 400 else "Refused"
    answer.url = "https://www.googleapis.com/"
    answer.headers.update(headers or {})
    answer._content = body if isinstance(body, bytes) else b"" if body is None else json.dumps(body).encode()
    return answer
