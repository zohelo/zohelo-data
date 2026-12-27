"""Which hosts answer in Poland but not abroad? One TCP check per host by a few public check-host.net nodes."""
import json
import socket
import time

import requests

from ingestion.common.report import annotate

HOSTS = ("www.gov.pl", "api.dane.gov.pl", "www.knf.gov.pl", "mapy.geoportal.gov.pl", "plikplaski.mf.gov.pl")
NODES = ("pl1", "pl2", "de1", "fr2", "us1")
JSON = {"Accept": "application/json"}
asked = {}
for host in HOSTS:
    params = [("host", f"{host}:443")] + [("node", f"{n}.node.check-host.net") for n in NODES]
    asked[host] = requests.get("https://check-host.net/check-tcp", params=params, headers=JSON, timeout=15).json()
    time.sleep(1)
time.sleep(10)
for host in HOSTS:
    try:
        socket.create_connection((host, 443), timeout=6).close()
        out = {"runner": "connected"}
    except OSError as error:
        out = {"runner": str(error)}
    if "request_id" in asked[host]:
        found = requests.get(f"https://check-host.net/check-result/{asked[host]['request_id']}", headers=JSON, timeout=15).json()
        out |= {n.split(".")[0]: "ok" if r and r[0] and "time" in r[0] else json.dumps(r)[:60] for n, r in found.items()}
    else:
        out["check"] = asked[host]
    annotate("notice", host, out)
