"""Checks the addresses and names in the list of datasets."""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlsplit

WDI_SOURCE_ID = "world_bank_wdi"


EUROSTAT_SOURCE_ID = "eurostat"


_DATASET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.$-]{0,127}$")


_SOURCE_ALIASES = {
    "wdi": WDI_SOURCE_ID,
    "world_bank": WDI_SOURCE_ID,
    WDI_SOURCE_ID: WDI_SOURCE_ID,
    EUROSTAT_SOURCE_ID: EUROSTAT_SOURCE_ID,
}


_EUROSTAT_PATH_RE = re.compile(
    r"^/eurostat/api/(?:comext/)?dissemination/sdmx/2\.1/data/([^/]+)/?$",
    re.IGNORECASE,
)


_EUROSTAT_ALLOWED_QUERY_KEYS = {"format", "lang", "compressed"}


class FullSourceAdapterError(ValueError):
    """A catalogue, distribution descriptor, or local payload is invalid."""


def _validated_eurostat_data_url(url: str, dataset_id: str) -> tuple[str, set[str]]:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "ec.europa.eu"
        or parsed.port is not None
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
    ):
        raise FullSourceAdapterError(f"Eurostat inventory has an unsafe TSV URL for {dataset_id!r}")
    match = _EUROSTAT_PATH_RE.fullmatch(parsed.path)
    if match is None or match.group(1).upper() != dataset_id.upper():
        raise FullSourceAdapterError(f"Eurostat inventory TSV URL does not match dataset {dataset_id!r}")
    query = parse_qsl(parsed.query, keep_blank_values=True)
    if len({key.lower() for key, _ in query}) != len(query):
        raise FullSourceAdapterError(f"Eurostat inventory has duplicate TSV URL parameters for {dataset_id!r}")
    query_keys: set[str] = set()
    for key, value in query:
        normalized = key.lower()
        if normalized not in _EUROSTAT_ALLOWED_QUERY_KEYS:
            raise FullSourceAdapterError(f"Eurostat inventory has an unsafe TSV URL parameter {key!r}")
        if normalized == "format" and value.upper() != "TSV":
            raise FullSourceAdapterError(f"Eurostat inventory TSV URL has non-TSV format for {dataset_id!r}")
        query_keys.add(normalized)
        if normalized == "compressed" and value.lower() != "true":
            raise FullSourceAdapterError(f"Eurostat inventory TSV URL disables compression for {dataset_id!r}")
    return url, query_keys


def _validated_eurostat_structure_url(url: str, dataset_id: str) -> str:
    parsed = _official_eurostat_url(url, f"structure URL for {dataset_id!r}")
    pattern = re.compile(
        r"^/eurostat/api/dissemination/sdmx/2\.1/dataflow/ESTAT/([^/]+)/?$",
        re.IGNORECASE,
    )
    match = pattern.fullmatch(parsed.path)
    if match is None or match.group(1).upper() != dataset_id.upper():
        raise FullSourceAdapterError(f"Eurostat inventory structure URL does not match dataset {dataset_id!r}")
    query = parse_qsl(parsed.query, keep_blank_values=True)
    allowed = {"references", "format"}
    if any(key.lower() not in allowed for key, _ in query):
        raise FullSourceAdapterError(f"Eurostat inventory has an unsafe structure URL for {dataset_id!r}")
    return url


def _validated_eurostat_codelist_url(url: str, dataset_id: str) -> str:
    parsed = _official_eurostat_url(url, f"codelist URL for {dataset_id!r}")
    pattern = re.compile(
        r"^/eurostat/api/dissemination/sdmx/3\.0/structure/codelist/ESTAT/"
        r"([^/]+)/([^/]+)$",
        re.IGNORECASE,
    )
    match = pattern.fullmatch(parsed.path)
    if match is None or match.group(1).upper() != dataset_id.upper():
        raise FullSourceAdapterError(f"Eurostat inventory codelist URL does not match code {dataset_id!r}")
    query = parse_qsl(parsed.query, keep_blank_values=True)
    allowed = {"format", "formatversion"}
    if any(key.lower() not in allowed for key, _ in query):
        raise FullSourceAdapterError(f"Eurostat inventory has an unsafe codelist URL for {dataset_id!r}")
    formats = [value.upper() for key, value in query if key.lower() == "format"]
    if formats != ["TSV"]:
        raise FullSourceAdapterError(f"Eurostat inventory codelist URL is not TSV for {dataset_id!r}")
    return url


def _validated_eurostat_metadata_url(url: str, dataset_id: str) -> str:
    parsed = _official_eurostat_url(url, f"metadata URL for {dataset_id!r}")
    if parsed.path != "/eurostat/api/dissemination/files":
        raise FullSourceAdapterError(f"Eurostat inventory has an unsafe metadata URL for {dataset_id!r}")
    query = parse_qsl(parsed.query, keep_blank_values=True)
    if len(query) != 1 or query[0][0].lower() != "file":
        raise FullSourceAdapterError(f"Eurostat inventory has an unsafe metadata URL for {dataset_id!r}")
    expected = f"metadata/{dataset_id}.sdmx.zip".lower()
    if query[0][1].lower() != expected:
        raise FullSourceAdapterError(f"Eurostat inventory metadata URL does not match code {dataset_id!r}")
    return url


def _official_eurostat_url(url: str, label: str):
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "ec.europa.eu"
        or parsed.port is not None
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
    ):
        raise FullSourceAdapterError(f"Eurostat inventory has an unsafe {label}")
    return parsed


def _inventory_type(inventory_kind: str) -> str:
    if not isinstance(inventory_kind, str):
        raise FullSourceAdapterError("inventory kind must be a string")
    normalized = inventory_kind.strip().lower()
    aliases = {
        "data": "data",
        "eurostat_inventory": "data",
        "codelist": "codelist",
        "eurostat_inventory_codelist": "codelist",
        "metadata": "metadata",
        "eurostat_inventory_metadata": "metadata",
    }
    try:
        return aliases[normalized]
    except KeyError:
        raise FullSourceAdapterError(f"unsupported Eurostat inventory kind {inventory_kind!r}") from None


def _source(source_id: str) -> str:
    if not isinstance(source_id, str):
        raise FullSourceAdapterError("source_id must be a string")
    source = _SOURCE_ALIASES.get(source_id.strip().lower())
    if source is None:
        raise FullSourceAdapterError(f"unsupported full-distribution source {source_id!r}")
    return source


def _decode_text(body: bytes | str, label: str) -> str:
    if isinstance(body, str):
        return body.lstrip("\ufeff")
    if not isinstance(body, bytes):
        raise FullSourceAdapterError(f"{label} must be bytes or text")
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FullSourceAdapterError(f"{label} is not valid UTF-8") from exc


def _heading(value: str) -> str:
    return " ".join(value.strip().lower().split())


def _validate_dataset_id(dataset_id: str, line_number: int) -> None:
    if not _DATASET_RE.fullmatch(dataset_id):
        raise FullSourceAdapterError(f"Eurostat inventory row {line_number} has an invalid dataset code")


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].rsplit(":", 1)[-1]
