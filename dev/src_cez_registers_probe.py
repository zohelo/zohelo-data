"""Read-only probe 2 (1 Dec 2026, sources lane): layouts of the three Centrum e-Zdrowia registers on dane.gov.pl
(PLS-041 pharmacies XLS, PLS-042 medicinal products XML, PLS-043 wholesalers CSV) and how their area names and
TERYT codes match gold.dim_geography (read only). GET only, one request at a time, 3 s apart; nothing is written.
Prints column and attribute NAMES, counts and value counts of closed code lists only (status, type, procedure,
category, voivodeship and powiat names); never a record's name, address, owner, manager or identifier.
"""

import csv
import io
import json
import re
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

UA = "zohelo-data/1.0 (+https://zohelo.com; data@zohelo.com)"
API = "https://api.dane.gov.pl/1.4/datasets/{d}/resources?per_page=100&page=1&sort=id"
LIMIT = 3800
LAST = [0.0]
CLOSED = re.compile(
    r"^(stan_apteki|rodzaj_apteki|rodzaj_zezwolenia|wojewodztwo|typ_ulicy|hurtownia_status|hurtownia_rodzaj|"
    r"hurtownia_adres_województwo|rodzajPreparatu|typProcedury|kategoriaDostepnosci|skasowane|zakazStosowaniaUZwierzat|"
    r"status|rodzaj|sprzedaz_wysylkowa|apteka_calodobowa|.*czy.*|.*sprzedaz.*)$",
    re.I,
)
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")


def emit(title, data):
    msg = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)
    b = msg.encode("utf-8")
    if len(b) > LIMIT:
        msg = b[: LIMIT - 4].decode("utf-8", "ignore") + "…"
    msg = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::notice title={title}::{msg}", flush=True)


def get(url, timeout=300):
    wait = 3.0 - (time.time() - LAST[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
                LAST[0] = time.time()
                return body, dict(r.headers)
        except Exception as exc:  # noqa: BLE001
            LAST[0] = time.time()
            print("retry", url, type(exc).__name__, flush=True)
            if attempt == 2:
                raise
            time.sleep(15 * (attempt + 1))


def newest(d, fmt):
    body, _ = get(API.format(d=d), 120)
    rs = [i["attributes"] for i in json.loads(body)["data"] if (i["attributes"].get("format") or "").lower() == fmt]
    return sorted(rs, key=lambda a: str(a.get("data_date")))[-1]


def col_profile(name, vals):
    ne = [v for v in vals if v]
    c = Counter(ne)
    e = {"c": name[:60], "ne": len(ne), "nd": len(c)}
    if CLOSED.match(name) and len(c) <= 60:
        e["v"] = dict(c.most_common(60))
    elif ne and all(DATE.match(v) for v in ne[:200]):
        e["range"] = [min(ne)[:10], max(ne)[:10]]
    return e


def norm(s):
    s = unicodedata.normalize("NFC", (s or "").strip().lower())
    return re.sub(r"^(powiat|gmina|m\.\s*st\.|miasto)\s+", "", s)


def geo_names():
    from ingestion.common.r2 import catalog

    g = catalog().load_table(("gold", "dim_geography")).scan(
        selected_fields=("terc_code", "name_pl", "level_name")).to_arrow().to_pylist()
    woj = {norm(r["name_pl"]): r["terc_code"] for r in g if r["level_name"] == "wojewodztwo"}
    pow_ = defaultdict(list)
    gm = defaultdict(list)
    codes = set()
    for r in g:
        if r["level_name"] == "powiat":
            pow_[(r["terc_code"][:2], norm(r["name_pl"]))].append(r["terc_code"])
        if r["level_name"] == "gmina":
            gm[(r["terc_code"][:4], norm(r["name_pl"]))].append(r["terc_code"])
            codes.add(r["terc_code"])
    return woj, pow_, gm, codes


def match(rows, woj_k, pow_k, gm_k, terc_k, geo):
    woj, pow_, gm, codes = geo
    out = Counter()
    unmatched_woj, unmatched_pow, ambiguous = Counter(), Counter(), Counter()
    for r in rows:
        w = woj.get(norm(r.get(woj_k)))
        out["woj_ok" if w else "woj_no"] += 1
        if not w:
            unmatched_woj[r.get(woj_k)] += 1
            continue
        p = pow_.get((w, norm(r.get(pow_k))), [])
        out[f"pow_{min(len(p), 2)}"] += 1
        if not p:
            unmatched_pow[f"{w}:{r.get(pow_k)}"] += 1
        elif len(p) > 1:
            ambiguous[f"{w}:{r.get(pow_k)}"] += 1
        else:
            gg = gm.get((p[0], norm(r.get(gm_k))), [])
            out[f"gm_{min(len(gg), 2)}"] += 1
        t = (r.get(terc_k) or "").strip()
        if t:
            out["terc_in_geo" if t in codes else "terc_not_in_geo"] += 1
            if p and len(p) == 1:
                out["terc_in_named_powiat" if t[:4] == p[0] else "terc_other_powiat"] += 1
        else:
            out["terc_empty"] += 1
    return {"counts": dict(out), "unmatched_woj": dict(unmatched_woj.most_common(20)),
            "unmatched_pow": dict(unmatched_pow.most_common(25)), "ambiguous_pow": dict(ambiguous.most_common(10))}


def pharmacies(geo):
    import xlrd

    a = newest(1925, "xls")
    body, h = get(a["file_url"])
    wb = xlrd.open_workbook(file_contents=body, on_demand=True)
    info = {"bytes": len(body), "magic": body[:8].hex(), "lm": h.get("Last-Modified"), "data_date": a["data_date"],
            "sheets": [(s.name, s.nrows, s.ncols) for s in wb.sheets()]}
    sh = wb.sheet_by_index(0)
    head = [re.sub(r"\s+", "_", str(c.value).strip().lower()) for c in sh.row(0)]
    rows = []
    types = Counter()
    for i in range(1, sh.nrows):
        row = sh.row(i)
        types.update(c.ctype for c in row)
        rows.append({head[j]: (str(row[j].value).strip() if j < len(row) else "") for j in range(len(head))})
    info["cell_types"] = dict(types)
    info["header"] = head
    emit("cez pharmacies xls: layout", info)
    emit("cez pharmacies xls: columns", [col_profile(n, [r[n] for r in rows]) for n in head])
    ids = Counter(r.get("identyfikator_apteki") for r in rows)
    active = [r for r in rows if (r.get("stan_apteki") or "").upper() == "AKTYWNA"]
    emit("cez pharmacies xls: ids and geography (active)", {
        "rows": len(rows), "ids_repeated": sum(1 for v in ids.values() if v > 1),
        "id_shape": dict(Counter(re.sub(r"\d", "9", k or "") for k in ids).most_common(5)),
        "active": len(active), **match(active, "wojewodztwo", "powiat", "gmina", "terc", geo)})


def products():
    a = newest(397, "xml")
    body, h = get(a["file_url"])
    attrs = defaultdict(Counter)
    closed = defaultdict(Counter)
    atc_per, pack_per, atc_shape, atc_first = Counter(), Counter(), Counter(), Counter()
    ids, nums = Counter(), Counter()
    valid = Counter()
    stack, cur_atc, cur_pack = [], 0, 0
    for ev, el in ET.iterparse(io.BytesIO(body), events=("start", "end")):
        tag = el.tag.split("}")[-1]
        if ev == "start":
            stack.append(tag)
            if tag in ("produktLeczniczy", "opakowanie", "substancjaCzynna", "drogaPodania", "wytworcy", "produktyLecznicze"):
                for k, v in el.attrib.items():
                    attrs[tag][k] += 1
                    if CLOSED.match(k):
                        closed[f"{tag}.{k}"][v] += 1
            if tag == "produktLeczniczy":
                cur_atc = cur_pack = 0
                ids[el.attrib.get("id")] += 1
                nums[el.attrib.get("numerPozwolenia")] += 1
                w = el.attrib.get("waznoscPozwolenia") or ""
                valid["date" if DATE.match(w) else (w if len(w) < 20 else "other")] += 1
        else:
            if tag == "kodATC":
                cur_atc += 1
                code = (el.text or "").strip()
                atc_shape[re.sub(r"[A-Z]", "A", re.sub(r"\d", "9", code))] += 1
                atc_first[code[:1] if not code.startswith("Q") else "Q" + code[1:2]] += 1
            if tag == "opakowanie":
                cur_pack += 1
            if tag == "produktLeczniczy":
                atc_per[min(cur_atc, 4)] += 1
                pack_per[min(cur_pack, 6)] += 1
            stack.pop()
            el.clear()
    emit("cez products xml: attributes", {"bytes": len(body), "lm": h.get("Last-Modified"), "data_date": a["data_date"],
                                          "attrs": {k: dict(v) for k, v in attrs.items()}})
    emit("cez products xml: values", {
        "products": sum(ids.values()), "ids_none": ids.get(None, 0), "ids_repeated": sum(1 for v in ids.values() if v > 1),
        "id_shape": dict(Counter(re.sub(r"\d", "9", k or "None") for k in ids).most_common(5)),
        "permit_numbers_repeated": sum(1 for k, v in nums.items() if v > 1 and k), "permit_empty": nums.get("", 0) + nums.get(None, 0),
        "validity": dict(valid.most_common(10)), "atc_per_product": dict(atc_per), "packs_per_product": dict(pack_per),
        "atc_shape": dict(atc_shape.most_common(12)), "atc_first": dict(atc_first.most_common(40)),
        "closed": {k: dict(v.most_common(25)) for k, v in closed.items()}})


def wholesalers(geo):
    a = newest(2134, "csv")
    body, h = get(a["file_url"])
    text = body.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    head, data = rows[0], rows[1:]
    recs = [dict(zip(head, r)) for r in data]
    named = [n for n in head if not n.startswith("zakres_")]
    zak = [n for n in head if n.startswith("zakres_")]
    emit("cez wholesalers csv: header", {"bytes": len(body), "lm": h.get("Last-Modified"), "data_date": a["data_date"],
                                         "columns": len(head), "zakres_columns": len(zak), "zakres_distinct": len(set(zak)),
                                         "other_columns": named, "zakres_first": zak[:3], "zakres_last": zak[-3:]})
    active = [r for r in recs if r.get("hurtownia_status") == "Aktywna"]
    emit("cez wholesalers csv: columns and geography (active)", {
        "cols": [col_profile(n, [r.get(n, "") for r in recs]) for n in named if not re.search(r"nazwa|ulic|numer|kod_poczt|poczta|miejscow|opis|uwagi|wlasc|właśc|osob", n, re.I)],
        "ids_repeated": sum(1 for v in Counter(r.get("hurtownia_unikalneId") for r in recs).values() if v > 1),
        "active": len(active),
        **match(active, "hurtownia_adres_województwo", "hurtownia_adres_powiat", "hurtownia_adres_gmina", "hurtownia_adres_terc", geo)})


def main():
    geo = geo_names()
    for step in (lambda: pharmacies(geo), products, lambda: wholesalers(geo)):
        try:
            step()
        except Exception as exc:  # noqa: BLE001
            emit("cez probe error", {"error": f"{type(exc).__name__}: {str(exc)[:300]}"})


if __name__ == "__main__":
    main()
