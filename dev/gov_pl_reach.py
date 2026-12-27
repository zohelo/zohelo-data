"""Do the Polish government hosts accept this runner again? One TCP connection per host."""
import socket

from ingestion.common.report import annotate

out = {}
for host in ("www.gov.pl", "api.dane.gov.pl", "www.knf.gov.pl", "mapy.geoportal.gov.pl", "plikplaski.mf.gov.pl"):
    try:
        socket.create_connection((host, 443), timeout=6).close()
        out[host] = "connected"
    except OSError as error:
        out[host] = str(error)
annotate("notice", "reach", out)
