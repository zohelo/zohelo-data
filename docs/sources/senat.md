# Senate of the Republic of Poland (`senat`)

**Register PLG-025, #482; route decision O50 (owner, 30 Nov 2026, #3241). Reviewing, not scheduled: Cloudflare
challenged the last Dev trial (46536533075).** No API or feed. Term XI is read by a polite weekly crawl of the server-rendered pages of www.senat.gov.pl that robots.txt allows (`Disallow: /gfx/`,
`/pdf/` only), with plain HTTP GET (no browser session), one connection, one request at a time at least 1.1 s apart,
a clear user agent, robots.txt read first in every run (`ingestion/to_landing/senat/`). A Cloudflare challenge,
HTTP 401/403/429 or a bot page stops the run without a retry trick; it is recorded on #3241 and the route goes back
to the owner. The dane.gov.pl XML of dataset 4648 is not read: it only indexes per-vote CSVs under `/gfx/`.

Pages (entity = one page, version = download time, written only when its parsed content changed): the sittings list
(`sittings_page_<nn>`, every run), the votes page of each sitting day (`day_<id>_<day>`: incremental by sitting, read
once, again only while its sitting runs and for the newest finished sitting), the print page of each vote with its
totals and each senator's mark (`vote_<id>`: once), the senators list (`senators`) and the clubs list (`clubs`), both
every run. Restart unit: one page; a run stops at 2,000 requests or 75 minutes and the next run continues (first load
about 3,500 pages, two or three runs). Never read: `/gfx/`, `/pdf/`, stenograms, speeches, per-club vote pages, senator
profiles and photos, bip.senat.gov.pl. Schedule once the owner confirms: weekly, Wednesday 19:20 UTC (O46).

Bronze (`ingestion/to_bronze/senat/`, strict parsers in `ingestion/to_landing/senat/pages.py`; an unknown layout is
rejected into `bronze.senat_rejected_files` with the reason): `senat_sittings`, `senat_day_votes`,
`senat_vote_results` (totals, senators per printed mark, and each senator's row as printed), `senat_senators`,
`senat_clubs`. Silver: `senat_sitting_days` (date of each day read from the printed dates), `senat_votes` (totals
empty until the vote's page is read, never 0), `senat_senators` (name and end of mandate only),
`senat_senator_votes` (vote × printed row: name, mark; `senator_id` only when the name matches exactly one senator),
`senat_clubs` (senator → club or circle, printed member count). Gold: entity tables `senate_sitting_days`,
`senate_votes`; build stage `build_senat` (blocks `sitting_days`, `votes`: counts of finished sittings per month and
per year, Poland, only periods with a sitting; unit `days` and `votings`, shared with the Sejm); draft KPIs
`senate_sitting_days`, `senate_votes` (no v2 map row).

Personal data (O50): senators are public office holders acting in office; their names, clubs and votes are public-role
data. Nothing else about them is collected.

Licence: the site's re-use conditions, section I of `/ponowne-wykorzystywanie-informacji-sektora-publicznego/` (free;
the source and the processing must be named; commercial reuse not addressed), quoted in `licence.csv`
`senat_psi_reuse`, status `open-conditional`.

Left out (later, separate Tasks): prints, committees, resolutions, bills and their texts, terms before XI.
