# Source definition: open questions

Each is one decision. Answers are recorded here with the date; only then does a statement become `confirmed`.

| # | Question | Status |
|---|---|---|
| Q1 | May the root allowlist of `repo_check` gain `.spec-engine`? | `confirmed` 22 Dec 2026: yes |
| Q2 | What should the eight unused register statuses be? | `confirmed` 22 Dec 2026: a script works out each source's status; only approve and stop are typed (#3709) |
| Q3 | What about `built`/`silver` entries without `Terms:`? | `confirmed` 22 Dec 2026: the record is mandatory; add the missing ones |
| Q4 | May a parked entry keep a declaration? | `confirmed` 22 Dec 2026: yes: the declaration is kept, without a schedule |
| Q5 | Is one "source" the register entry or the declaration? | `confirmed` 22 Dec 2026: one declaration (settings file) is one source; register entries are the origins it covers |
| Q6 | Which licence record decides publication? | `confirmed` 22 Dec 2026: `source.csv`/`licence.csv` is the one place; the register's copy is removed after the 5 disagreements are settled |
| Q7 | How are observed behaviours characterised, given no committed tests? | `confirmed` 22 Dec 2026: the existing check is extended; no test suite (#3710) |

## Q6 follow-up: the five disagreements (settled 22 Dec 2026)

| Source | Register says | Publication list says | Effect today |
|---|---|---|---|
| `news_feeds` | restricted | `press_headline_link` (headline and link only) | publishable |
| `un_wpp` | open-conditional (CC BY 3.0 IGO) | unresolved | held back |
| `irena_stat` | open-conditional (terms quote non-commercial use) | unresolved | held back |
| `kowr_markets` | open-conditional (gov.pl CC BY-SA 4.0) | unresolved | held back |
| `wipo_ip_stats` | restricted (no republishing of datasets) | unresolved | held back |

Settled (`confirmed`, 22 Dec 2026): `un_wpp` is published with a UN credit (#3707); `irena_stat` stays held back while
written permission is requested; `kowr_markets` stays held back as terms unknown; `news_feeds` and `wipo_ip_stats`
publish the same either way. The register's copy of the licence is removed by #3708.
