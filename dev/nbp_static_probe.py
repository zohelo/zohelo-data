"""Read-only probe of three NBP statistics files the owner copied from nbp.pl (30 Nov 2026): reachability from the
runner, size, Last-Modified, and structure (sheets / zip members). One request at a time, 3 s apart."""
import io, json, re, time, zipfile, requests
UA = "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"
URLS = [
    "https://static.nbp.pl/dane/monetarno-finansowa/podaz_bilansowa_en.xlsx",
    "https://static.nbp.pl/dane/monetarno-finansowa/nalez_zobow_banki_en.zip",
    "https://static.nbp.pl/dane/monetarno-finansowa/nalez_zobow_mif_en.zip",
]
def sheets(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    names = re.findall(r'<sheet [^>]*name="([^"]+)"', z.read("xl/workbook.xml").decode("utf-8"))
    dims = []
    for i, n in enumerate(names[:12], 1):
        try:
            x = z.read(f"xl/worksheets/sheet{i}.xml")[:3000].decode("utf-8", "replace")
            m = re.search(r'<dimension ref="([^"]+)"', x); dims.append((n, m.group(1) if m else "?"))
        except KeyError:
            dims.append((n, "?"))
    return dims
r = requests.get("https://static.nbp.pl/robots.txt", headers={"User-Agent": UA}, timeout=30)
print(f"::notice title=robots::{r.status_code} {len(r.content)} B")
for u in URLS:
    time.sleep(3)
    try:
        r = requests.get(u, headers={"User-Agent": UA}, timeout=120)
    except Exception as e:
        print(f"::warning title={u.rsplit('/',1)[1]}::{type(e).__name__}: {str(e)[:150]}"); continue
    info = {"status": r.status_code, "bytes": len(r.content), "type": r.headers.get("content-type"), "last_modified": r.headers.get("last-modified")}
    if r.status_code == 200:
        try:
            if u.endswith(".zip"):
                z = zipfile.ZipFile(io.BytesIO(r.content))
                info["members"] = [(m.filename, m.file_size) for m in z.infolist()][:15]
                first = next((m for m in z.infolist() if m.filename.lower().endswith((".xlsx", ".xls"))), None)
                if first and first.filename.lower().endswith(".xlsx"):
                    info["first_sheets"] = sheets(z.read(first))
            else:
                info["sheets"] = sheets(r.content)
        except Exception as e:
            info["parse_error"] = f"{type(e).__name__}: {str(e)[:120]}"
            info["head"] = r.content[:80].decode("latin-1", "replace")
    print(f"::notice title={u.rsplit('/',1)[1]}::{json.dumps(info, ensure_ascii=False)[:1500]}")
