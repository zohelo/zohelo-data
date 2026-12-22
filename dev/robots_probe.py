"""One-off: which URLs named by the page-reading sources does robots.txt close? Reads robots.txt only. Not for merge."""
import json
from pathlib import Path
import re

from ingestion.common import robots

SOURCES = """arimr_payments barometr_zawodow cepik cie_sio companies_house epo_statistics gddkia_gpr gddkia_mop
gis_sanitary gpw_ebi gtfs_wroclaw gus_culture gus_culture_participation gus_health gus_tourism imgw_archive
internet_gov_broadband kgpsp_interventions knf_banking knf_espi knf_pensions knf_warnings kowr_markets kprm_work_list
krus mf_jst_budgets mf_public_debt mf_state_budget mf_treasury_debt mrpips_social_assistance mrpips_unemployment
ms_isws mz_health_bulletin nfz_waiting_times nid_monuments pig_boreholes policja_statistics pzh_epimeld
release_calendars sdds_calendar senat sw_statistics ulc_airports un_sdg undata undp_hdr uprp_statistics
ure_prices wipo_ip_stats world_bank_findex zus_psz""".split()

closed, errors, hosts = {}, {}, set()
for source in SOURCES:
    files = list(Path("ingestion/to_landing", source).rglob("*.py")) + [Path("ingestion/sources", f"{source}.yaml")]
    text = "\n".join(f.read_text() for f in files if f.exists())
    lines = [line for line in text.splitlines() if not line.strip().startswith("#")]
    urls = set(re.findall(r"https?://[A-Za-z0-9.-]+\.[a-z]{2,}(?:/[^\s\"'<>)\]{}|\\]*)?", "\n".join(lines)))
    for url in sorted(urls):
        if "github.com" in url or "zohelo.com" in url:
            continue
        hosts.add(url.split("/")[2])
        try:
            robots.check(url)
        except robots.Disallowed:
            closed.setdefault(source, []).append(url[:150])
        except Exception as error:  # an unreachable host is reported, not a verdict
            errors.setdefault(source, type(error).__name__)
print("::notice title=robots closed::" + json.dumps({k: v[:4] for k, v in closed.items()}))
print("::notice title=robots unreachable::" + json.dumps(errors))
print("::notice title=robots hosts::" + json.dumps({"sources": len(SOURCES), "hosts": len(hosts)}))
