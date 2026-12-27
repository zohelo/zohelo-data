"""Is www.gov.pl up, and for whom? One TCP check by check-host.net's public nodes per host, plus this runner's own hosts."""
import json
import socket
import time

import requests

from ingestion.common.report import annotate

own = {}
for host in ("www.gov.pl", "dane.gov.pl", "api.dane.gov.pl", "samorzad.gov.pl", "static.dane.gov.pl", "archiwum.gddkia.gov.pl", "bdl.stat.gov.pl"):
    try:
        address = socket.gethostbyname(host)
        socket.create_connection((address, 443), timeout=6).close()
        own[host] = f"{address} connected"
    except OSError as error:
        own[host] = str(error)
annotate("notice", "runner", own)
JSON = {"Accept": "application/json"}
for host in ("www.gov.pl", "dane.gov.pl"):
    try:
        asked = requests.get("https://check-host.net/check-tcp", params={"host": f"{host}:443", "max_nodes": 30}, headers=JSON, timeout=15).json()
        time.sleep(12)
        found = requests.get(f"https://check-host.net/check-result/{asked['request_id']}", headers=JSON, timeout=15).json()
        annotate("notice", host, {
            f"{asked['nodes'][n][0]} {n.split('.')[0]} {asked['nodes'][n][4]}": "ok" if r and r[0] and "time" in r[0] else json.dumps(r)[:60]
            for n, r in found.items()})
    except Exception as error:
        annotate("warning", host, repr(error)[:300])
