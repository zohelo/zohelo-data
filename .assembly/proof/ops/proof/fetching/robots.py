"""Scenario check of FETCH-004: robots.txt and certificates in one way.

Written by the architect before the code. Certificates are made here and shown by a server on this machine; the other
servers and the clock are those of ops/proof/publisher.py, the kept copies lie in ops/proof/files.py. enforce() is
agreed in .assembly/agreed/ingestion/to_landing/patterns/http.py. What it relies on besides:

    kept certificate    the text INTERMEDIATE of the package ingestion/to_landing/<source>/, as sw_statistics has it
                        today. enforce(<source>) checks every request of the process with the roots of the package
                        certifi and this certificate, also the one for robots.txt
    a wrong certificate raises PublisherError "<address>: certificate not trusted" at the first try, in ask() and in
                        every other request after enforce()
    verify=False        raises PublisherError "certificate checks are never switched off" before anything leaves: in
                        ask(), after enforce() in every request, and when it is set in a session
    a copy              _control/robots/<host>.json in the bucket of the lakehouse: {"host", "read", "status", "text"},
                        "read" is the time as "2026-12-27T12:00:00Z". It is used until it is 24 hours old. Only an
                        answer that counts (not 429 and not 500 or more) is kept
    no storage          robots.txt is then asked for as if there was no copy, and the run goes on
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
import contextlib
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import ssl
import tempfile
import threading
from typing import Any
from unittest import mock

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
import requests

from ops.proof.cases import Cases
from ops.proof.files import Files
from ops.proof.publisher import Publisher, answer, rules_of
from ops.proof.store import BUCKETS

PROVES = [
    "ingestion/common/robots.py",
    "ingestion/to_landing/patterns/http.py",
    "ingestion/to_landing/sw_statistics/__init__.py",
]
COPY = "_control/robots/x.example.json"
CLOSED = "User-agent: *\nDisallow: /closed/\n"
OLDER = "User-agent: *\nDisallow: /older/\n"


def certificate(name: str, signer: tuple[x509.Name, Any] | None = None) -> tuple[bytes, bytes, x509.Name, Any]:
    """A certificate and its key as text, with its name and key; without a signer it is signed by itself."""
    key, subject = ec.generate_private_key(ec.SECP256R1()), x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    issuer, by = signer or (subject, key)
    now = datetime.now(UTC)
    made = (
        x509.CertificateBuilder(issuer, subject, key.public_key(), x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
        .add_extension(x509.BasicConstraints(ca=signer is None, path_length=None), critical=True)
        .sign(by, hashes.SHA256())
    )
    form = serialization.Encoding.PEM
    secret = key.private_bytes(form, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return made.public_bytes(form), secret, subject, key


@contextmanager
def server() -> Iterator[tuple[str, str, list[str]]]:
    """A server whose certificate no root knows: its address, the certificate that signed it, what it was asked."""
    asked: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            asked.append(self.path)
            body = CLOSED.encode() if self.path == "/robots.txt" else b"ok"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: Any) -> None:
            """Prints nothing."""

    root, _, subject, key = certificate("The missing part")
    shown, secret, _, _ = certificate("localhost", (subject, key))
    running = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    running.handle_error = lambda *_: None  # type: ignore[method-assign]
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "shown.pem"
        file.write_bytes(shown + secret)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(file)
    running.socket = context.wrap_socket(running.socket, server_side=True)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    plain = {name: value for name, value in os.environ.items() if "CA_BUNDLE" not in name and name != "SSL_CERT_FILE"}
    try:
        with mock.patch.dict(os.environ, {**plain, "NO_PROXY": "localhost", "no_proxy": "localhost"}, clear=True):
            yield f"https://localhost:{running.server_port}", root.decode(), asked
    finally:
        running.shutdown()
        running.server_close()


def kept_certificate() -> str:
    """sw_statistics with the certificate of our server instead of the one of sw.gov.pl."""
    from ingestion.common import robots
    from ingestion.to_landing import sw_statistics

    with (
        Files(),
        server() as (address, root, asked),
        mock.patch.object(sw_statistics, "INTERMEDIATE", root),
        rules_of("sw_statistics"),
    ):
        robots.check(f"{address}/open")
        with contextlib.suppress(robots.Disallowed):
            robots.check(f"{address}/closed/a")
            return "the closed page is open"
        body = requests.get(f"{address}/open").text
    return "rules read, no certificate error" if body == "ok" and "/robots.txt" in asked else f"{body} {asked}"


def other_roots() -> str:
    """With a kept certificate the ordinary roots still count, and the real one is a certificate."""
    import certifi

    from ingestion.to_landing import sw_statistics

    with Publisher({"https://y.example/": [answer(200)]}) as publisher, rules_of("sw_statistics"):
        requests.get("https://y.example/")
        given = publisher.asked[-1].verify
        text = Path(given).read_text(encoding="utf-8") if isinstance(given, str) else ""
    ordinary = Path(certifi.where()).read_text(encoding="utf-8").strip() in text
    return f"ordinary {ordinary}, kept {sw_statistics.INTERMEDIATE.strip() in text}"


def wrong(ask: Callable[[str], Any]) -> str:
    """Nothing is kept for the source gus_dbw."""
    with Files(), server() as (address, _, asked), rules_of("gus_dbw"):
        try:
            ask(address)
        except Exception as fault:
            text = str(fault)
            named = type(fault).__name__ == "PublisherError" and text.startswith(address)
            return f"failed: {text.split(': ', 1)[-1]}" if named and not asked else f"{text}, asked {asked}"
    return "no error"


def tried_once() -> str:
    """A wrong certificate is not asked for four times."""
    from ingestion.to_landing.patterns import http

    fault = requests.exceptions.SSLError("certificate verify failed")
    with Publisher({"https://y.example/a": [fault]}) as publisher:
        try:
            http.ask("https://y.example/a")
        except http.PublisherError as error:
            return f"{len(publisher.asked)} request, {error}"
    return "no error"


def switched_off(ask: Callable[[str], Any]) -> str:
    """verify=False: nothing may reach the publisher."""
    plain = {name: value for name, value in os.environ.items() if "CA_BUNDLE" not in name}
    with (
        mock.patch.dict(os.environ, plain, clear=True),
        Publisher({"https://y.example/a": [answer(200)]}) as publisher,
        rules_of("gus_dbw"),
    ):
        try:
            ask("https://y.example/a")
        except Exception as fault:
            return f"refused: {fault}" if not publisher.asked else f"sent, then {fault}"
    return "sent"


def by_ask(url: str) -> Any:
    """Through the one way to ask."""
    from ingestion.to_landing.patterns import http

    return http.ask(url, verify=False)


def by_session(url: str) -> Any:
    """Set in a session."""
    with requests.Session() as session:
        session.verify = False
        return session.get(url)


def robots_of(url: str) -> Any:
    """The rules for an address."""
    from ingestion.common import robots

    return robots.check(url)


def copy(hours: float | None, again: Any = None, storage: bool = True) -> tuple[str, dict[str, Any]]:
    """A run that asks for two addresses of a host of which a copy that old is kept."""
    from ingestion.common import robots

    robots.host_rules.cache_clear() if hasattr(robots.host_rules, "cache_clear") else None
    with Files() as files:
        if hours is not None:
            read = (datetime.now(UTC) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
            old = {"host": "x.example", "read": read, "status": 200, "text": OLDER}
            files.put(COPY, json.dumps(old).encode(), BUCKETS[1])
        closed = []
        address = "https://x.example/robots.txt"
        off = mock.patch.dict(os.environ, {} if storage else {"STORAGE_LAKEHOUSE_BUCKET_NAME": "none"})
        with Publisher({address: [again or answer(200, CLOSED)]}) as publisher, rules_of("gus_dbw"), off:
            for path in ("closed/a", "older/a"):
                try:
                    robots.check(f"https://x.example/{path}")
                except robots.Disallowed:
                    closed.append(path[:-2])
        kept = json.loads(files.read(COPY, BUCKETS[1])) if COPY in files.keys("", BUCKETS[1]) else {}
    return f"{publisher.urls(robots=True).count(address)} requests, closed: {', '.join(closed)}", kept


def renewed(hours: float | None) -> str:
    """A new copy with its time."""
    said, kept = copy(hours)
    age = datetime.now(UTC) - datetime.fromisoformat(kept.get("read", "2000-01-01T00:00:00Z"))
    good = said == "1 requests, closed: closed" and timedelta(seconds=-1) <= age < timedelta(minutes=2)
    whole = {**kept, "read": ""} == {"host": "x.example", "read": "", "status": 200, "text": CLOSED}
    return "1 request, new time kept" if good and whole else f"{said} {kept}"


def main() -> int:
    """All scenarios of FETCH-004."""
    cases = Cases()
    cases.same("S-FETCH-004-1", "sw_statistics", found=kept_certificate, expected="rules read, no certificate error")
    cases.same("S-FETCH-004-1", "the other roots", found=other_roots, expected="ordinary True, kept True")
    failed = "failed: certificate not trusted"
    for words, ask in {
        "self-made certificate, a file": requests.get,
        "self-made certificate, robots.txt": lambda url: robots_of(f"{url}/a"),
    }.items():
        cases.same("S-FETCH-004-2", words, found=lambda ask=ask: wrong(ask), expected=failed)
    once = "1 request, https://y.example/a: certificate not trusted"
    cases.same("S-FETCH-004-2", "ask() tries once", found=tried_once, expected=once)
    never = "refused: certificate checks are never switched off"
    for words, ask in {
        "verify=False": lambda url: requests.get(url, verify=False),
        "verify=False in ask()": by_ask,
        "verify=False in a session": by_session,
    }.items():
        cases.same("S-FETCH-004-3", words, found=lambda ask=ask: switched_off(ask), expected=never)
    old = "0 requests for robots.txt"
    cases.same(
        "S-FETCH-004-4",
        "_control/robots/x.example.json, 23 h old",
        found=lambda: copy(23)[0].replace("0 requests, closed: older", old),
        expected=old,
    )
    cases.same("S-FETCH-004-5", "25 h old", found=lambda: renewed(25), expected="1 request, new time kept")
    cases.same("S-FETCH-004-5", "no copy yet", found=lambda: renewed(None), expected="1 request, new time kept")
    cases.same(
        "S-FETCH-004-5",
        "the server is down",
        found=lambda: copy(None, again=answer(503)),
        expected=("1 requests, closed: closed, older", {}),
    )
    cases.same(
        "S-FETCH-004-5",
        "no storage",
        found=lambda: copy(None, storage=False)[0],
        expected="1 requests, closed: closed",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
