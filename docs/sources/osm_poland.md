# OpenStreetMap, Poland (`osm_poland`)

**Built on the owner's release route (O49); register CD-027 `built` (#3262, PR #3266).** Every automated route to the
Polish voivodeship extracts or to counts per voivodeship refuses automated clients by robots.txt: download.geofabrik.de
`Disallow: *.osm.pbf`, taginfo `Disallow: /api`, download.openstreetmap.fr `Disallow: /` (Dev probes of #3262, 26 Nov
2026). O44: that is never gone around, so the owner takes the files by hand.

Route: the owner downloads the 16 files `https://download.geofabrik.de/europe/poland/<voivodeship>-latest.osm.pbf` in
a browser and attaches them, unrenamed or as `<voivodeship>-<YYMMDD>.osm.pbf` (YYMMDD = the extract date), to a
GitHub release of this repository tagged `osm-poland-YYYY-MM` (a pre-release is fine). The first,
`osm-poland-2026-11`, holds the extracts of 29 Nov 2026, 16 files, 2,161 MB. Yearly, or whenever the owner chooses;
there is no schedule, so the dataflow is dispatched by hand after a new release. Landing (`ingestion/to_landing/osm_poland/`)
reads only that release: the GitHub API and the asset downloads of this repository. It never contacts Geofabrik or an
OpenStreetMap server. The newest `osm-poland-*` tag must hold exactly the 16 voivodeship files, each once and all of
one date, or nothing is landed. Each extract is downloaded once (the size is checked against the release), read once
with DuckDB spatial `ST_ReadOSM`, and reduced before Landing to the number of objects per kind (node, way, relation),
tag key and value as tagged. The PBF is not stored. Entity = one voivodeship (`counts_<voivodeship>`); version = the
extract date. An asset already landed (same release asset id and size) is not downloaded again.

Counted tag keys (closed list): amenity, building, craft, emergency, healthcare, highway, historic, landuse, leisure,
man_made, natural, office, power, public_transport, railway, shop, sport, tourism. Every value of these keys is kept as
tagged. Names, addresses, opening hours, other keys, geometry and individual objects are never stored.

Bronze `bronze.osm_poland_tag_counts`: one row per voivodeship × kind × key × value, every landed release (each is a
snapshot of its own). Silver `silver.osm_poland_tag_counts`: grain voivodeship × extract date × kind × key × value.
Tests: grain, closed lists, and `osm_poland_entities_in_silver` (every Bronze copy yields Silver rows, and every extract
date holds all 16 voivodeships). Gold build stage `build_osm_poland`: one block per key, measures
`osm_poland:<key>:osm_objects:<kind>` (breakdown `{"value": …}` plus the key's total), frequency D at the extract
date, geography = the voivodeship's TERC key. There is no Poland total, because Geofabrik's extracts overlap at the
borders. Unit `osm_objects`. kpi false: no KPI yet.

Long tail in Gold (#3266 review): OSM allows any value, so the tagged values include misspellings, `a;b` multi-values
and free text (for example `shop=<a shop's name>`). Silver keeps every value as tagged; the Gold build stage gives a
value its own series only when it has at least 100 objects in Poland for that kind at that extract date (the sum over
the 16 voivodeship files, which counts border objects twice and serves only as the threshold). The objects of rarer
values stay in the key's total, so a key's value rows sum to at most its total. The threshold is applied to each
release, so a value can enter or leave between releases. It must stay in place before any OSM measure becomes a KPI.

Licence: ODbL 1.0 (https://www.openstreetmap.org/copyright: "You are free to copy, distribute, transmit and adapt our
data, as long as you credit OpenStreetMap and its contributors. If you alter or build upon our data, you may
distribute the result only under the same license."). Attribution: "© OpenStreetMap contributors". `licence.csv`
`odbl_1_0`, `share_alike` true; any published OSM-based series carries ODbL.
