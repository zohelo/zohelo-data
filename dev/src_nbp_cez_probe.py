"""Read-only probe for Task #3390 (30 Nov 2026): NBP statistics files on static.nbp.pl and the
Centrum e-Zdrowia datasets on api.dane.gov.pl.

GET only, one request at a time, at least 1 s apart per host, robots.txt honoured; nothing is written
anywhere. Details go to the job log; the summary goes to at most ten notices.
"""

import io
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import zipfile
import xml.etree.ElementTree as ET

UA = "zohelo-data-research/1.0 (+https://zohelo.com)"
LAST: dict[str, float] = {}
ROBOTS: dict[str, object] = {}
LIMIT = 3800

NBP = "https://static.nbp.pl/"
NBP_FILES = {
    "core": ["dane/inflacja/core.xlsx"],
    "expect": ["dane/statystyka/oczekiwania-inflacyjne/oczekiwania-inflacyjne-przedsiebiorstw-en.xlsx"],
    "banks": [
        "dane/sektor-bankowy/dane_sektora_bankowego_EN.xlsx",
        "dane/sektor-bankowy/pozycje_pozabilansowe_OTC_EN.xlsx",
        "dane/sektor-bankowy/Loans_and_advances.xlsx",
        "dane/sektor-bankowy/Liabilities.xlsx",
        "dane/sektor-bankowy/Income_statement.xlsx",
        "dane/sektor-bankowy/Derivatives-otc.xlsx",
    ],
    "capital": ["dane/statystyka/inne/capital_adequacy_corep_its.xlsx"],
    "finacc": [
        "dane/statystyka/rachunki-finansowe/krf.xlsx",
        "dane/statystyka/rachunki-finansowe/krf_szeregi.xlsx",
        "dane/statystyka/rachunki-finansowe/KRF_w-t-w.xlsx",
        "dane/statystyka/rachunki-finansowe/KRF_w-t-w_Szeregi.xlsx",
        "dane/statystyka/rachunki-finansowe/rrf.xlsx",
        "dane/statystyka/rachunki-finansowe/rrf_szeregi.xlsx",
    ],
    "funds": ["dane/statystyka/inne/investment-funds-statistics-quaterly-data.xlsx"],
    "cash": [
        "dane/statystyka/obrot-gotowkowy/structure.xlsx",
        "dane/statystyka/obrot-gotowkowy/lodgements-withdrawals.xlsx",
        "dane/statystyka/obrot-gotowkowy/frequency-rate.xlsx",
    ],
    "instr": [f"dane/statystyka/inne/Instrumenty{y}a.xlsx" for y in (26, 25, 24, 23, 22)],
    "yields": ["dane/rynki/rynki.xlsx"],
    "slos": ["dane/rynek-kredytowy/source-net.xlsx", "dane/rynek-kredytowy/source-dif.xlsx"],
    "cards": [
        "systemy/platniczy/cards_number.xlsx",
        "systemy/platniczy/transactions_number.xlsx",
        "systemy/platniczy/transactions_value.xlsx",
        "systemy/platniczy/ATMs.xlsx",
        "systemy/platniczy/aquiring.xlsx",
    ],
    "reserves": ["dane/aktywa-rezerwowe/rez_m.xlsx", "dane/aktywa-rezerwowe/rez_y.xlsx"],
    "pap": ["dane/bilans-platniczy/pap.xlsx", "dane/bilans-platniczy/pap.zip"],
    "services": ["dane/bilans-platniczy/mhu-dane-en.xlsx"],
}
API = "https://api.dane.gov.pl/1.4/"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def emit(title, data):
    msg = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)
    b = msg.encode("utf-8")
    if len(b) > LIMIT:
        msg = b[: LIMIT - 4].decode("utf-8", "ignore") + "…"
    msg = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::notice title={title}::{msg}", flush=True)


def fetch(url, n=40_000_000, timeout=60):
    netloc = urllib.parse.urlsplit(url).netloc
    wait = 1.0 - (time.time() - LAST.get(netloc, 0))
    if wait > 0:
        time.sleep(wait)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return {"st": r.status, "lm": r.headers.get("last-modified"), "ct": r.headers.get("content-type"), "body": r.read(n)}
    except urllib.error.HTTPError as e:
        return {"st": e.code, "err": f"HTTP {e.code}"}
    except Exception as e:
        return {"err": f"{type(e).__name__}: {str(e)[:100]}"}
    finally:
        LAST[netloc] = time.time()


def allowed(url):
    p = urllib.parse.urlsplit(url)
    host = f"{p.scheme}://{p.netloc}"
    if host not in ROBOTS:
        r = fetch(host + "/robots.txt", 200_000, 30)
        rp = urllib.robotparser.RobotFileParser()
        if r.get("st") == 200:
            txt = r["body"].decode("utf-8", "replace")
            print(f"=== ROBOTS {host}\n{txt[:1500]}\n=== END", flush=True)
            rp.parse(txt.splitlines())
            ROBOTS[host] = (rp, "200")
        elif r.get("st") in (404, 410):
            rp.parse([])
            ROBOTS[host] = (rp, str(r["st"]))
        else:
            ROBOTS[host] = (None, r.get("err") or str(r.get("st")))
    rp, note = ROBOTS[host]
    if rp is None:
        return False, f"robots.txt {note}"
    return rp.can_fetch("zohelo-data-research", url), f"robots.txt {note}"


def years(values):
    ys = set()
    for v in values:
        for m in re.finditer(r"(?<!\d)(19[5-9]\d|20[0-2]\d)(?!\d)", v):
            ys.add(int(m.group(1)))
    return ys


def xlsx_summary(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    names = z.namelist()
    strings = []
    if "xl/sharedStrings.xml" in names:
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
        for si in root.findall("m:si", NS):
            strings.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    sheets = [s.get("name") for s in wb.find("m:sheets", NS)]
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    targets = [r.get("Target") for r in rels if r.get("Type", "").endswith("/worksheet")]
    dims = []
    serial = set()
    for t in targets[: len(sheets)]:
        path = "xl/" + t.lstrip("/").removeprefix("xl/")
        if path not in names:
            dims.append("?")
            continue
        head = z.read(path)
        m = re.search(rb'<dimension ref="([^"]+)"', head[:4000])
        dims.append(m.group(1).decode() if m else "?")
        for v in re.findall(rb"<c r=\"A\d+\"[^>]*><v>([0-9.]+)</v>", head[:3_000_000]):
            x = float(v)
            if 18000 < x < 47000:  # Excel date serials 1949..2028
                serial.add(1900 + int(x / 365.25))
            elif 1950 <= x <= 2029 and x == int(x):
                serial.add(int(x))
    ys = years(strings) | serial
    return {
        "sheets": [f"{s}:{d}" for s, d in zip(sheets, dims)][:25],
        "n_sheets": len(sheets),
        "years": [min(ys), max(ys)] if ys else None,
        "head": [s[:90] for s in strings[:4]],
    }


def nbp():
    groups = {}
    for group, paths in NBP_FILES.items():
        out = []
        for p in paths:
            url = NBP + p
            ok, note = allowed(url)
            if not ok:
                out.append({"f": p.rsplit("/", 1)[-1], "err": note})
                continue
            r = fetch(url)
            row = {"f": p.rsplit("/", 1)[-1], "st": r.get("st"), "err": r.get("err")}
            if r.get("st") == 200:
                body = r["body"]
                row.update(kb=round(len(body) / 1024), lm=r.get("lm"))
                try:
                    if p.endswith(".zip"):
                        z = zipfile.ZipFile(io.BytesIO(body))
                        row["members"] = [f"{i.filename}:{round(i.file_size / 1024)}KB" for i in z.infolist()][:10]
                    else:
                        row.update(xlsx_summary(body))
                except Exception as e:
                    row["parse"] = f"{type(e).__name__}: {str(e)[:80]}"
            print("NBP", json.dumps(row, ensure_ascii=False), flush=True)
            out.append({k: v for k, v in row.items() if v is not None})
        groups[group] = out
    print("=== ROBOTS NOTE static.nbp.pl:", ROBOTS.get("https://static.nbp.pl", (None, "?"))[1], flush=True)
    # Notices: pack groups into at most 6 notices
    batch, size, k = {}, 0, 1
    for g, rows in groups.items():
        s = len(json.dumps(rows, ensure_ascii=False))
        if batch and size + s > LIMIT - 200:
            emit(f"nbp {k}", batch)
            batch, size, k = {}, 0, k + 1
        batch[g] = rows
        size += s
    if batch:
        emit(f"nbp {k}", batch)


def api_json(url):
    ok, note = allowed(url)
    if not ok:
        return None, note
    r = fetch(url, 5_000_000, 60)
    if r.get("st") != 200:
        return None, r.get("err") or str(r.get("st"))
    try:
        return json.loads(r["body"]), None
    except ValueError:
        return None, "not JSON"


def cez():
    inst, err = api_json(API + "institutions/51")
    a = (inst or {}).get("data", {}).get("attributes", {})
    head = {"inst": a.get("title"), "abbr": a.get("abbreviation"), "website": a.get("website"), "err": err}
    data = None
    for path in ("institutions/51/datasets?per_page=100", "datasets?institution[id]=51&per_page=100"):
        data, err = api_json(API + path)
        if data and data.get("data"):
            head["list"] = path
            break
    datasets = (data or {}).get("data", [])
    head["n"] = len(datasets)
    head["list_err"] = err
    rows = []
    for d in datasets:
        at = d.get("attributes", {})
        print("=== DATASET", d.get("id"), json.dumps(at, ensure_ascii=False)[:6000], flush=True)
        lic = {k: at.get(k) for k in at if k.startswith("license") or k.startswith("licence")}
        res, rerr = api_json(API + f"datasets/{d.get('id')}/resources?per_page=100")
        rlist = []
        for r in (res or {}).get("data", []):
            ra = r.get("attributes", {})
            print("    RES", r.get("id"), json.dumps({k: ra.get(k) for k in ("title", "format", "file_size", "link", "download_url", "data_date", "modified", "created", "openness_score", "media_type")}, ensure_ascii=False), flush=True)
            rlist.append(ra)
        dates = sorted(str(x.get("data_date") or "")[:10] for x in rlist if x.get("data_date"))
        fmts = sorted({str(x.get("format")) for x in rlist})
        rows.append({
            "id": d.get("id"),
            "t": (at.get("title") or "")[:90],
            "lic": at.get("license_name") or lic.get("license_chosen") or lic,
            "freq": at.get("update_frequency"),
            "mod": str(at.get("modified") or "")[:10],
            "cr": str(at.get("created") or "")[:10],
            "nres": len(rlist),
            "fmt": fmts,
            "dd": [dates[0], dates[-1]] if dates else None,
            "kb": sum(int(x.get("file_size") or 0) for x in rlist) // 1024,
            "rerr": rerr,
        })
    emit("cez head", head)
    batch, size, k = [], 0, 1
    for row in rows:
        s = len(json.dumps(row, ensure_ascii=False))
        if batch and size + s > LIMIT - 100:
            emit(f"cez {k}", batch)
            batch, size, k = [], 0, k + 1
        batch.append(row)
        size += s
    if batch:
        emit(f"cez {k}", batch)


if __name__ == "__main__":
    nbp()
    cez()
