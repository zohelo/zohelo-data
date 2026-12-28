"""The one place that talks to Google Drive (STORE-007).

The addresses: https://oauth2.googleapis.com/token, https://www.googleapis.com/drive/v3/ and, to begin an upload,
https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&fields=id,sha256Checksum with name and parents as
JSON. Its answer has the header Location: the address for the pieces, each with "Content-Range: bytes 0-8388607/<size>".
308 means "go on" with the header Range: "bytes=0-8388607" for what has arrived, or no such header when nothing has. The
question what has arrived is an empty piece with "Content-Range: bytes */<size>"; it answers 200 with the file when all
is there. A list names its fields: fields=nextPageToken,files(id,name,size,sha256Checksum)."""

from collections.abc import Callable, Iterable
from typing import Any

import requests

FOLDER = "zohelo-data second copy"
PIECE = 8 * 1024 * 1024


class KeyRefused(Exception):
    """The owner took the right back, or the settings are wrong or empty ("invalid_grant", "invalid_client", or an empty
    setting). The text names no key."""


class NotEqual(Exception):
    """The stored file has another content than what was sent; the text holds the name of the file."""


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

    def files(self) -> list[dict[str, Any]]:
        """All files of the folder: {"name", "id", "size" (a number), "sha256Checksum"}. An empty list without a folder;
        only put makes the folder."""

    def put(self, name: str, chunks: Iterable[bytes], size: int) -> str:
        """Sends a file of this size; the chunks may have any length. The id of the file. No more than PIECE and one
        chunk are held in memory."""

    def read(self, id: str, start: int, size: int) -> bytes:
        """This part of a file."""

    def free(self) -> int | None:
        """The bytes that are left in the plan; None when it has no limit."""
