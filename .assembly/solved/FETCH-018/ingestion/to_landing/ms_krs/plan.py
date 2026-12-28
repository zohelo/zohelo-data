"""What is asked next and what an answer is reduced to."""

from __future__ import annotations

from datetime import date
import json
from typing import Any

from ingestion.to_landing.ms_krs import PARTS, SOURCE, specs
from ingestion.to_landing.patterns import bulk_file

KRS_AUTHORITY = "RA000484"  # GLEIF registration authority code of the Krajowy Rejestr Sądowy


# The allowlist: reduced field → path in the answer below ``odpis``. Nothing else is kept. A branch of a foreign
# entrepreneur (oddział przedsiębiorcy zagranicznego) has its entity data under other section names (FOREIGN).
HEADER = {
    "register": "naglowekA.rejestr",
    "extract_kind": "rodzaj",
    "state_as_of": "naglowekA.stanZDnia",
    "registered_on": "naglowekA.dataRejestracjiWKRS",
    "last_entry_number": "naglowekA.numerOstatniegoWpisu",
    "last_entry_on": "naglowekA.dataOstatniegoWpisu",
    "position_state": "naglowekA.stanPozycji",
    "legal_form": "dane.dzial1.danePodmiotu.formaPrawna",
    "name": "dane.dzial1.danePodmiotu.nazwa",
    "nip": "dane.dzial1.danePodmiotu.identyfikatory.nip",
    "regon": "dane.dzial1.danePodmiotu.identyfikatory.regon",
    "has_opp_status": "dane.dzial1.danePodmiotu.czyPosiadaStatusOPP",
    "seat_country": "dane.dzial1.siedzibaIAdres.siedziba.kraj",
    "seat_voivodeship": "dane.dzial1.siedzibaIAdres.siedziba.wojewodztwo",
    "seat_powiat": "dane.dzial1.siedzibaIAdres.siedziba.powiat",
    "seat_gmina": "dane.dzial1.siedzibaIAdres.siedziba.gmina",
    "seat_town": "dane.dzial1.siedzibaIAdres.siedziba.miejscowosc",
    "share_capital": "dane.dzial1.kapital.wysokoscKapitaluZakladowego.wartosc",
    "share_capital_currency": "dane.dzial1.kapital.wysokoscKapitaluZakladowego.waluta",
}

FOREIGN = (
    ("dane.dzial1.danePodmiotu.", "dane.dzial1.danePodmiotuZagranicznego."),
    ("dane.dzial1.siedzibaIAdres.", "dane.dzial1.siedzibaIAdresPodmiotuZagranicznego."),
)

RESTRUCTURING = "postepowanieRestrukturyzacyjneNaprawczePrzymusowaRestrukturyzacjaUporzadkowanaLikwidacja"


def _at(node: Any, path: str) -> Any:
    for part in path.split("."):
        node = node.get(part) if isinstance(node, dict) else None
    return node


def _scalar(value: Any) -> Any:
    return value if isinstance(value, (str, int, bool)) else None


def _items(value: Any) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def reduce(krs: str, document: Any, requested_on: str) -> dict[str, Any]:
    """The allowlisted entity-level record of one answer; raises ValueError on an answer for another number."""
    odpis = document.get("odpis") if isinstance(document, dict) else None
    if not isinstance(odpis, dict) or _at(odpis, "naglowekA.numerKRS") != krs:
        raise ValueError(f"answer is not the extract of {krs}")
    record: dict[str, Any] = {"krs_number": krs, "requested_on": requested_on, "http_status": 200}
    for field, path in HEADER.items():
        value = _scalar(_at(odpis, path))
        for domestic, foreign in FOREIGN:
            if value is None and path.startswith(domestic):
                value = _scalar(_at(odpis, foreign + path[len(domestic) :]))
        record[field] = value
    main = _items(_at(odpis, "dane.dzial3.przedmiotDzialalnosci.przedmiotPrzewazajacejDzialalnosci"))
    record["main_pkd"] = [
        ".".join(str(item.get(key) or "") for key in ("kodDzial", "kodKlasa", "kodPodklasa")) for item in main
    ]
    status = _at(odpis, "dane.dzial6")
    status = status if isinstance(status, dict) else {}
    liquidation = _items(status.get("likwidacja"))
    bankruptcy = _items(status.get("postepowanieUpadlosciowe"))
    record["liquidation_entries"] = len(liquidation)
    record["liquidation_ended"] = sum(1 for item in liquidation if item.get("zakonczenieLikwidacji"))
    record["bankruptcy_entries"] = len(bankruptcy)
    record["bankruptcy_ended"] = sum(1 for item in bankruptcy if item.get("opisZakonczeniaProcesuUpadlosci"))
    record["restructuring_entries"] = len(_items(status.get(RESTRUCTURING)))
    record["dissolution_entry"] = bool(status.get("rozwiazanieUniewaznienie"))
    return record


def encode(records: dict[str, dict[str, Any]]) -> bytes:
    """One JSON line per KRS number, sorted by number and by key: the same records give the same bytes."""
    lines = [
        json.dumps(records[krs], ensure_ascii=False, sort_keys=True, separators=(",", ":")) for krs in sorted(records)
    ]
    return ("\n".join(lines) + "\n").encode("utf-8") if lines else b""


def decode(body: bytes) -> dict[str, dict[str, Any]]:
    records = {}
    for line in body.decode("utf-8").splitlines():
        record = json.loads(line)
        records[record["krs_number"]] = record
    return records


def part_of(krs: str) -> str:
    return f"extracts_{int(krs) % PARTS:02d}"


def selection(upto: str | None = None) -> list[str]:
    """KRS numbers of the GLEIF entities registered in KRS (exactly ten digits), ascending."""
    from ingestion.common.r2 import catalog

    table = catalog().load_table(("silver", "gleif_legal_entities"))
    rows = table.scan(
        row_filter=f"registration_authority_id == '{KRS_AUTHORITY}'",
        selected_fields=("registration_authority_entity_id",),
    ).to_arrow()
    numbers = {
        value
        for value in rows.column("registration_authority_entity_id").to_pylist()
        if value and len(value) == 10 and value.isascii() and value.isdigit()
    }
    return sorted(n for n in numbers if upto is None or n <= upto)


def held_parts(client: Any, bucket: str, landing_root: str) -> dict[str, dict[str, Any]]:
    """Every part with its receipts, the records of its newest copy and the bulletin day it is settled through."""
    from ingestion.common.bulk_bronze import read_raw

    parts = {}
    for spec in specs():
        held = bulk_file.landed(client, bucket, bulk_file.prefix(SOURCE, spec["entity"], landing_root))
        records = decode(read_raw(client, bucket, SOURCE, held[-1])) if held else {}
        through = (held[-1].get("detail") or {}).get("bulletin_through") if held else None
        parts[spec["entity"]] = {
            "entity": spec["entity"],
            "held": held,
            "records": records,
            "through": date.fromisoformat(through) if through else None,
        }
    return parts
