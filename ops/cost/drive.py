"""The one place that talks to Google Drive: a pass from the token address, the folder of the second copy and its files.

Only the package requests is used, through the function send of the class Drive. Nothing is deleted here, and no message
holds a pass, a key or an account address."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from hashlib import sha256
import re
import time
from typing import Any

import requests

OAUTH_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/drive/v3"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
FOLDER = "zohelo-data second copy"
FOLDER_KIND = "application/vnd.google-apps.folder"
FOLDER_QUERY = f"name = '{FOLDER}' and mimeType = '{FOLDER_KIND}' and trashed = false"
PIECE = 8 * 1024 * 1024
PAGE = 1000
TIMEOUT = 60  # seconds
WAITS = (1, 2, 4, 8, 16)  # seconds before each try again
RATE_REASONS = ("rateLimitExceeded", "userRateLimitExceeded")


class NotEqual(Exception):
    """The stored file has not the SHA-256 that was worked out while sending it."""


class KeyRefused(Exception):
    """The owner has taken the right back, or the keys are not set; the text holds no key."""


def _pieces(chunks: Iterable[bytes]) -> Iterator[bytes]:
    """The chunks cut into pieces of PIECE bytes; only the last piece may be shorter."""
    held = bytearray()
    for chunk in chunks:
        held += chunk
        while len(held) >= PIECE:
            yield bytes(held[:PIECE])
            del held[:PIECE]
    if held:
        yield bytes(held)


def _tried_again(answer: requests.Response) -> bool:
    """True for an answer that asks to be tried again: 429, 5xx, or 403 for a rate limit."""
    if answer.status_code == 403:
        return _reason(answer) in RATE_REASONS
    return answer.status_code == 429 or answer.status_code >= 500


def _reason(answer: requests.Response) -> str:
    """The reason that a refusal gives, such as rateLimitExceeded; "" when the answer gives none."""
    try:
        return str(answer.json()["error"]["errors"][0]["reason"])
    except (ValueError, KeyError, IndexError, TypeError):
        return ""


def _oauth_error(answer: requests.Response) -> str:
    """The word that the token address gives as its error, such as invalid_grant; "" when it gives none."""
    try:
        return str(answer.json()["error"])
    except (ValueError, KeyError, TypeError):
        return ""


def _reached(answer: requests.Response) -> int:
    """The byte after the last one the upload holds, as a status answer names it; 0 when it names none."""
    span = re.fullmatch(r"bytes=0-(\d+)", answer.headers.get("Range", ""))
    return int(span[1]) + 1 if span else 0


class Drive:
    """The folder of the second copy. Nothing is asked before the first function is called. The pass is kept until an
    answer 401 says that it has ended; then a new one is made and the request is sent once more."""

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        refresh_token: str,
        send: Callable[..., requests.Response] = requests.request,
    ) -> None:
        """send: used for every request as send(method, address, headers=..., params=..., data=..., json=...)."""
        self._data = {
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
        self._send = send
        self._pass: str | None = None
        self._folder: str | None = None

    def files(self) -> list[dict[str, Any]]:
        """All files of the folder: {"name", "id", "size" (a number), "sha256Checksum"}. An empty list without a folder;
        only put makes the folder."""
        folder = self._find_folder()
        if folder is None:
            return []
        found: list[dict[str, Any]] = []
        params = {
            "q": f"'{folder}' in parents and trashed = false",
            "fields": "nextPageToken,files(id,name,size,sha256Checksum)",
            "pageSize": str(PAGE),
        }
        while True:
            page = self._ask("GET", f"{API}/files", params=params).json()
            found += [
                {
                    "name": item["name"],
                    "id": item["id"],
                    "size": int(item["size"]),
                    "sha256Checksum": item["sha256Checksum"],
                }
                for item in page["files"]
            ]
            if "nextPageToken" not in page:
                return found
            params = {**params, "pageToken": page["nextPageToken"]}

    def put(self, name: str, chunks: Iterable[bytes], size: int) -> str:
        """Sends a file of this size; the chunks may have any length. The id of the file, if its SHA-256 is the same.
        Else NotEqual. No more than PIECE and one chunk are held in memory."""
        folder = self._folder_for_put()
        start = self._ask(
            "POST",
            UPLOAD,
            params={"uploadType": "resumable", "fields": "id,sha256Checksum"},
            json={"name": name, "parents": [folder]},
        )
        place = start.headers["Location"]
        answer = start
        digest = sha256()
        sent = 0
        for piece in _pieces(chunks):
            digest.update(piece)
            answer = self._piece(place, piece, sent, size)
            sent += len(piece)
        stored = answer.json()
        if stored["sha256Checksum"] != digest.hexdigest():
            raise NotEqual(f"{name}: the stored file differs from the one sent")
        return str(stored["id"])

    def read(self, id: str, start: int, size: int) -> bytes:
        """This part of a file."""
        answer = self._ask(
            "GET",
            f"{API}/files/{id}",
            params={"alt": "media"},
            headers={"Range": f"bytes={start}-{start + size - 1}"},
        )
        return answer.content

    def free(self) -> int | None:
        """The bytes that are left in the plan; None when it has no limit."""
        quota = self._ask("GET", f"{API}/about", params={"fields": "storageQuota"}).json()["storageQuota"]
        if "limit" not in quota:
            return None
        return int(quota["limit"]) - int(quota["usage"])

    def _find_folder(self) -> str | None:
        """The id of the folder of the second copy; None when it is not there."""
        if self._folder is None:
            listed = self._ask("GET", f"{API}/files", params={"q": FOLDER_QUERY, "fields": "files(id)"}).json()
            if listed["files"]:
                self._folder = listed["files"][0]["id"]
        return self._folder

    def _folder_for_put(self) -> str:
        """The id of the folder of the second copy, made when it is not there."""
        folder = self._find_folder()
        if folder is None:
            made = self._ask(
                "POST", f"{API}/files", params={"fields": "id"}, json={"name": FOLDER, "mimeType": FOLDER_KIND}
            )
            folder = made.json()["id"]
        self._folder = folder
        return folder

    def _ask(self, method: str, address: str, **asked: Any) -> requests.Response:
        """One request with the pass, sent again after the waits when Google asks; an answer still refused raises
        requests.HTTPError."""
        answer = self._request(method, address, **asked)
        for wait in WAITS:
            if not _tried_again(answer):
                break
            time.sleep(wait)
            answer = self._request(method, address, **asked)
        answer.raise_for_status()
        return answer

    def _request(self, method: str, address: str, **asked: Any) -> requests.Response:
        """The answer to one request with the pass; after an answer 401 a new pass is made and sent once more."""
        if self._pass is None:
            self._pass = self._new_pass()
        answer = self._call(method, address, **asked)
        if answer.status_code == 401:
            self._pass = self._new_pass()
            answer = self._call(method, address, **asked)
        return answer

    def _piece(self, place: str, piece: bytes, begin: int, size: int) -> requests.Response:
        """Sends one piece that begins at byte begin. After a refusal that asks to be tried again it waits, asks
        where the upload stands and goes on from that byte; the answer of the piece that ends the file is returned."""
        at = begin
        refusals = 0
        answer = self._send_part(place, piece, at, size)
        while _tried_again(answer) and refusals < len(WAITS):
            time.sleep(WAITS[refusals])
            refusals += 1
            answer = self._request("PUT", place, headers={"Content-Range": f"bytes */{size}"})
            if answer.status_code == 308:
                at = _reached(answer)
                answer = self._send_part(place, piece[at - begin :], at, size)
        answer.raise_for_status()
        return answer

    def _send_part(self, place: str, part: bytes, at: int, size: int) -> requests.Response:
        """The bytes of a piece from byte at on, sent as one request of the upload."""
        span = f"bytes {at}-{at + len(part) - 1}/{size}"
        return self._request("PUT", place, data=part, headers={"Content-Range": span})

    def _call(self, method: str, address: str, **asked: Any) -> requests.Response:
        """The request itself, with the pass in its header."""
        headers = {"Authorization": f"Bearer {self._pass}", **asked.pop("headers", {})}
        return self._send(method, address, headers=headers, timeout=TIMEOUT, **asked)

    def _new_pass(self) -> str:
        """A new pass of one hour from the token address; KeyRefused when the keys are missing or taken back."""
        if not all(self._data[name] for name in ("client_id", "client_secret", "refresh_token")):
            raise KeyRefused("the keys of the second copy are not set")
        answer = self._send("POST", OAUTH_URL, data=self._data, timeout=TIMEOUT)
        word = _oauth_error(answer)
        if word in ("invalid_grant", "invalid_client"):
            raise KeyRefused(f"the right of the second copy was taken back: {word}")
        answer.raise_for_status()
        return str(answer.json()["access_token"])
