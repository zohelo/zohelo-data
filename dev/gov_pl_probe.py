"""Where does the connection to www.gov.pl stop? One TCP attempt per address, no retries. No R2 use."""
import socket
import time
import urllib.request

from ingestion.common.report import annotate

out: dict = {}
for host in ("www.gov.pl", "dane.gov.pl", "stat.gov.pl", "www.nfz.gov.pl"):
    rows = []
    try:
        infos = sorted({(i[0].name, i[4][0]) for i in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)})
    except OSError as error:
        out[host] = f"dns: {error}"
        continue
    for family, address in infos:
        sock = socket.socket(getattr(socket, family), socket.SOCK_STREAM)
        sock.settimeout(8)
        start = time.monotonic()
        try:
            sock.connect((address, 443))
            result = "connected"
        except OSError as error:
            result = f"{type(error).__name__}: {error}"
        sock.close()
        rows.append(f"{address} {result} {time.monotonic() - start:.1f}s")
    out[host] = rows
request = urllib.request.Request("https://www.gov.pl/robots.txt", headers={"User-Agent": "zohelo-data/1.0"})
try:
    with urllib.request.urlopen(request, timeout=8) as response:
        out["robots"] = f"HTTP {response.status} {response.read(300)!r}"
except OSError as error:
    out["robots"] = str(error)
print(out)
annotate("notice", "gov.pl probe", out)
