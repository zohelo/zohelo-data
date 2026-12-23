# Issue audit

| repo | number | verdict | merge_target | module | requirement_ids | reason |
|---|---|---|---|---|---|---|
| zohelo-data | 3133 | close |  | fetching | FE-25 | reads once per process is on main (r2.read_receipt); GetObject since 26 Nov about 5.9M in 27 days, under the 10M free tier (Cloudflare analytics, 23 Dec; runs paused part of the time) |
| zohelo-data | 1592 | rewrite |  | source-definition | SD-DEC-07 SD-SCH-03 | text says daily and 3 runs in 7 days; gus_dbw is weekly (O46) and the stage rule gives 21 days for weekly |
| zohelo-data | 1590 | rewrite |  | source-definition | SD-DEC-07 SD-SCH-03 | same as #1592 for gus_bdl; last run failed on a website login timeout (run 51127313246) |
| zohelo-data | 1589 | rewrite |  | source-definition | SD-DEC-07 SD-SCH-03 | asks for a daily cron, which O46 and schedule --check refuse; the weekly entry still carries the initial filter |
| zohelo-data | 1588 | keep |  | fetching | FE-13 | not complete: 8 Dec inspect found 2267 of 2423 subgroups in Landing |
| zohelo-data | 1584 | keep |  | source-definition | SD-REG-04 | plg-001 licence.notes still says Terms: not established and has no attribution line |
| zohelo-data | 1583 | keep |  | source-definition | SD-REG-04 SD-LIC-01 | owner action not done: nbp licence key in seed_rows/source/_shared.csv is unresolved |
| zohelo-data | 1195 | keep |  | source-definition | SD-REG-01 | no register entry of family K and no demo_* declaration exists; owner decides if still wanted (Q8) |
| zohelo-data | 1193 | keep |  | source-definition | SD-REG-02 | no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open |
| zohelo-data | 1187 | keep |  | source-definition | SD-REG-02 | no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open |
| zohelo-data | 1184 | keep |  | source-definition | SD-DEC-07 | open alerts #3865 and #3666 for gus_dbw |
| zohelo-data | 1180 | keep |  | source-definition | SD-REG-02 | no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open |
| zohelo-data | 1177 | keep |  | source-definition | SD-DEC-07 | open alerts #3868 and #3637 for gus_bdl; schedule still the initial load |
| zohelo-data | 1176 | keep |  | fetching | FE-13 | initial load not proven complete (#1588) |
| zohelo-data | 1173 | keep |  | source-definition | SD-REG-02 | no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open |
| zohelo-data | 1168 | keep |  | source-definition | SD-REG-02 | no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open |
| zohelo-data | 1162 | keep |  | source-definition | SD-REG-04 | attribution sentence missing in plg-001 (#1584) |
| zohelo-data | 1161 | keep |  | source-definition | SD-REG-02 | no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open |
| zohelo-data | 1155 | keep |  | source-definition | SD-REG-02 | no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open |
| zohelo-data | 1148 | keep |  | source-definition | SD-REG-02 | no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open |
| zohelo-data | 1136 | keep |  | source-definition | SD-REG-02 | no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open |
| zohelo-data | 1100 | keep |  | source-definition | SD-REG-02 | domain_source_theme.csv does not exist in warehouse/seeds |
| zohelo-data | 1059 | keep |  | fetching | FE-10 | framework area; shared pattern used by 67 of 148 sources |
| zohelo-data | 1058 | keep |  | source-definition | SD-REG-02 | container; family K has no register entry (Q8) |
| zohelo-data | 1057 | keep |  | source-definition | SD-REG-02 | standing container for its register family |
| zohelo-data | 1056 | keep |  | source-definition | SD-REG-02 | standing container for its register family |
| zohelo-data | 1055 | keep |  | source-definition | SD-REG-02 | standing container for its register family |
| zohelo-data | 1054 | keep |  | source-definition | SD-REG-02 | standing container for its register family |
| zohelo-data | 1053 | keep |  | source-definition | SD-REG-02 | standing container for its register family |
| zohelo-data | 1052 | keep |  | source-definition | SD-REG-02 | standing container for its register family |
| zohelo-data | 1051 | keep |  | source-definition | SD-REG-02 | standing container for its register family |
| zohelo-data | 1050 | keep |  | source-definition | SD-REG-02 | standing container for its register family |
| zohelo-data | 1047 | keep |  | source-definition | SD-REG-02 | standing container for its register family |
| zohelo-data | 1046 | keep |  | source-definition | SD-REG-02 | standing container for its register family |
| zohelo-data | 3733 | keep |  | gold | GP-06 GP-32 | Not built: no script sets status; 299 of 306 KPIs are draft. Count in issue is outdated (script rule would publish 201, not 142). Switching waits for owner review (questions Q1). |
| zohelo-data | 3725 | rewrite |  | silver | SI-06 | S2 done in 09c9fe02 for the 9 listed tables; left: grain wording on 7 entity-model tables (audit 22 Dec S5). |
| zohelo-data | 3665 | close |  | gold | GP-10 GP-15 | Done: ops/gold_shape.yaml frequency_facts is empty, subject facts in models/gold/facts/, TIPS subject follow-up in seed_rows/indicator_subject/eurostat.csv. Time-value follow-up moved to Q3. |
| zohelo-data | 3661 | keep |  | gold | GP-07 | Not done: its own last comment keeps it open until two sources get owner uploads (UTK, CeZ). No ticket: needs the owner (Q4). |
| zohelo-data | 3649 | rewrite |  | gold | GP-31 | Mostly done; observations.py LEGACY_COLUMNS still keeps breakdown_json columns (ticket zohelo-data-drop-legacy-breakdown-columns). |
| zohelo-data | 2991 | close |  | gold | GP-10 | Done: ingestion/sources/senat.yaml, decision O50, poc_build_senat.sql and senate_votes.sql exist; source later parked by decision O52. |
| zohelo-data | 2816 | keep |  | gold | GP-04 | Not built: no per-series licence or share-alike handling in publish files; UIS map rows still needs-block. No ticket until Q2. |
| zohelo-data | 2517 | merge | #3733 | gold | GP-06 GP-32 | Obsolete method (poc_metrics_* models retired, D51); both KPIs have metric and licensed source, so the script decides. |
| zohelo-data | 2516 | merge | #3733 | gold | GP-06 GP-32 | Same as 2517. |
| zohelo-data | 2515 | merge | #3733 | gold | GP-06 GP-32 | Same as 2517. |
| zohelo-data | 2217 | rewrite |  | gold | GP-29 | No relationships test on poc_dim_measure.dataset_key in _gold.yml; a failing test is risky (14 orphan keys seen earlier), so add it as warn first. |
| zohelo-data | 1196 | keep |  | gold |  | Not started: no demo_ Gold models; only demo_namespaces declared in warehouse.yaml (Q6). |
| zohelo-data | 1192 | close |  | gold | GP-07 | Done: TERYT feeds the geography dimension (models/gold/poc_dim_geography.sql) and has KPI mappings; Gold v1 wording is superseded. |
| zohelo-data | 1186 | close |  | gold | GP-18 | Done: 22 KPIs mapped to gus_dbw with metrics; CPI and wage monthly measures are in seed_rows/kpi_measure. |
| zohelo-data | 1185 | close |  | gold | GP-07 | Done: gus_dbw per-block Gold built by warehouse/observations.py (issue 3661 comment, 0 rejected) and poc_build_dbw.sql. |
| zohelo-data | 1179 | close |  | gold | GP-18 | Done: 27 KPIs mapped to gus_bdl with semantic metrics. |
| zohelo-data | 1178 | close |  | gold | GP-07 | Done: gus_bdl per-block Gold (observations.py) and poc_build_bdl.sql. |
| zohelo-data | 1167 | close |  | gold | GP-18 | Done-when met: nbp_reference_rate and other NBP KPIs exist with metrics. Extra lombard/deposit/rediscount measures were a proposal only. |
| zohelo-data | 1166 | close |  | gold | GP-07 | Done: poc_build_nbp.sql feeds the facts; per-block Gold loaded (issue 3661 comment). |
| zohelo-data | 1160 | close |  | gold | GP-10 | Done: poc_build_prg.sql and geo_unit feed geography and geo files. |
| zohelo-data | 1154 | close |  | gold | GP-18 | Done: 27 KPIs mapped to world_bank_wdi with metrics. |
| zohelo-data | 1153 | close |  | gold | GP-07 | Done: poc_build_wdi.sql and per-block Gold (issue 3661 comment, 11 Dec). |
| zohelo-data | 1147 | close |  | gold | GP-18 | Done: 59 KPIs mapped to eurostat with metrics. |
| zohelo-data | 1146 | close |  | gold | GP-07 | Done in code: eurostat per-block writer (observations.py) and poc_build_eurostat.sql. Row completeness of the Eurostat rewrite was not checked against data. |
| zohelo-data | 1101 | merge | #3733 | gold | GP-32 | Count target (40 published in 8 domains) is met only when status is derived; the KPI proposals are now rows in seed_rows/kpi. |
| zohelo-data | 1099 | keep |  | gold | GP-16 | Container: catalogue models exist; gold.freshness is not built (publish.py lists it missing), Q5. |
| zohelo-data | 1085 | keep |  | gold |  | Epic, not started (Q6). |
| zohelo-data | 1084 | rewrite |  | gold | GP-30 | Published layer built; _portal_catalog writer and worker fallback still in code (ticket zohelo-data-retire-portal-catalog). |
| zohelo-data | 1081 | keep |  | gold | GP-16 | Epic: portal has a catalog panel but no lineage or runs pages; whether still wanted is Q7. |
| zohelo-data | 1076 | keep |  | gold | GP-22 | Epic: no audit record comparing published values with publishers (Q8). |
| zohelo-data | 1072 | close |  | gold | GP-27 | Done: publish writes v1/manifest.json from catalog.manifest_object; zohelo-bi no longer serves its own manifest or metric routes (apps/portal/server/published.test.ts). |
| zohelo-data | 1071 | merge | #3733 | gold | GP-32 | Catalogue seeds exist and dimensions/domain.yaml is gone; the only open target (40 published KPIs) follows from 3733. |
| zohelo-data | 1062 | keep |  | gold | GP-20 | Area container for the published layer. |
| zohelo-data | 1061 | keep |  | gold | GP-16 | Area container for metadata and semantic. |
| zohelo-data | 1060 | keep |  | shared | SI-08 | Area container for the warehouse. |
| zohelo-data | 3883 | keep | - | operations | OP-08 | False alert: heartbeat counts only the first 1000 runs; 40 dispatches by actor filter, 38 counted |
| zohelo-data | 3868 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51201332274 |
| zohelo-data | 3867 | keep | - | operations | OP-12 OP-36 | RecursionError fixed by 00f0d98f but not re-run; inspect also passed 60 minutes |
| zohelo-data | 3866 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3865 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3864 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3863 | close | - | operations | OP-09 | Same cause as #3862 (history over 1000 runs), fixed by #3814; scheduler run succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51451356981 |
| zohelo-data | 3862 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51451356981 |
| zohelo-data | 3861 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3860 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3859 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3858 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51434664865 |
| zohelo-data | 3857 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3856 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3855 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3854 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3853 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3852 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3851 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3850 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3849 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3848 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3847 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3846 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3845 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51254890130 |
| zohelo-data | 3844 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3843 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3842 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3841 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3840 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3839 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3838 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3837 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3836 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3835 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3834 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3833 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3832 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3831 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3830 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3829 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3828 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3827 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3826 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3825 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51319009970 |
| zohelo-data | 3824 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3823 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3822 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3821 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3820 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3819 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51373240328 |
| zohelo-data | 3818 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3817 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3816 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3815 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3813 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3812 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3811 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3809 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3808 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3807 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3806 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3805 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3804 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3803 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3802 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3801 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51250212416 |
| zohelo-data | 3800 | rewrite | - | operations | OP-12 | HTTP 429, limit 10 requests per second; then cancelled |
| zohelo-data | 3799 | merge | #3798 | operations | OP-02 OP-04 | Cancelled run with no green run of the same name since |
| zohelo-data | 3798 | rewrite | - | operations | OP-02 OP-04 | Run cancelled by hand 22 Dec and not green since; carries the re-run ticket for the group |
| zohelo-data | 3797 | merge | #3798 | operations | OP-02 OP-04 | API read timeout, later run cancelled |
| zohelo-data | 3796 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51307728786 |
| zohelo-data | 3795 | keep | - | operations | OP-12 OP-21 | Inspect lists 0 workbooks; cause unknown |
| zohelo-data | 3794 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51307749885 |
| zohelo-data | 3793 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51307762836 |
| zohelo-data | 3792 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51307745330 |
| zohelo-data | 3791 | keep | - | operations | OP-36 | robots.txt request ignores the pinned certificate bundle (robots.py Session.send) |
| zohelo-data | 3790 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51354009947 |
| zohelo-data | 3789 | keep | - | operations | OP-36 | robots.txt closes the publisher page; owner decides (questions Q4) |
| zohelo-data | 3788 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51354014171 |
| zohelo-data | 3787 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51307740845 |
| zohelo-data | 3786 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51307736706 |
| zohelo-data | 3785 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51307732752 |
| zohelo-data | 3784 | merge | #3764 | operations | OP-12 | Publisher unreachable: sejm robots.txt connect timeout |
| zohelo-data | 3780 | keep | - | operations | OP-12 | Two days fail with one repeated notice number; still failing 22 Dec |
| zohelo-data | 3779 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51310256604 |
| zohelo-data | 3774 | keep | - | operations | OP-16 OP-17 | Platform build failed 23 Dec; fix 92d711f7 merged, no build since to prove it |
| zohelo-data | 3773 | merge | #3764 | operations | OP-12 | Publisher unreachable: UNECE PXWeb kept failing |
| zohelo-data | 3772 | merge | #3764 | operations | OP-12 | Publisher unreachable: wwwold.pzh.gov.pl connect timeout |
| zohelo-data | 3771 | merge | #3764 | operations | OP-12 | Publisher unreachable: knf.gov.pl connect timeout |
| zohelo-data | 3770 | merge | #3798 | operations | OP-02 OP-04 | Older inspect result, later run cancelled |
| zohelo-data | 3769 | merge | #3764 | operations | OP-12 | Publisher unreachable: GUGiK WFS kept failing |
| zohelo-data | 3768 | merge | #3764 | operations | OP-12 | Publisher unreachable: GUGiK WFS kept failing |
| zohelo-data | 3767 | merge | #3764 | operations | OP-12 | Publisher unreachable: GUGiK address kept failing, again 23 Dec |
| zohelo-data | 3766 | merge | #3764 | operations | OP-12 | Publisher unreachable: plikplaski.mf.gov.pl connection error |
| zohelo-data | 3765 | merge | #3764 | operations | OP-12 | Publisher unreachable: knf.gov.pl connect timeout |
| zohelo-data | 3764 | keep | - | operations | OP-12 | Publisher unreachable from runners; one issue for all such publishers (questions Q3) |
| zohelo-data | 3697 | rewrite | - | operations | OP-06 OP-20 | Catalog cap is in code (#3696, #3760); receipts cached per process only; rest open (questions Q12) |
| zohelo-data | 3694 | merge | #3798 | operations | OP-02 OP-04 | Failed while R2 was switched off (11 Dec); later run cancelled |
| zohelo-data | 3693 | merge | #3764 | operations | OP-12 | Publisher unreachable: knf.gov.pl connect timeout |
| zohelo-data | 3673 | keep | - | operations | OP-12 | Broken CSV line stops the whole landing; owner decides (questions Q5) |
| zohelo-data | 3667 | merge | #3774 | operations | OP-16 | Gold observations wait for a green platform build |
| zohelo-data | 3666 | merge | #3774 | operations | OP-16 | Gold observations wait for a green platform build |
| zohelo-data | 3658 | merge | #3774 | operations | OP-16 | Gold observations wait for a green platform build |
| zohelo-data | 3656 | merge | #3764 | operations | OP-12 | Publisher unreachable: EEA catalogue record kept failing |
| zohelo-data | 3654 | keep | - | operations | OP-12 OP-21 | Inspect matches none of 5 listed workbooks on 23 Dec despite the 9 Dec name fix |
| zohelo-data | 3637 | close | - | operations | OP-04 | gus_bdl full dataflow, which includes landing inspect, succeeded: https://github.com/zohelo/zohelo-data/actions/runs/51201332274 |
| zohelo-data | 3626 | merge | #3798 | operations | OP-02 OP-04 | Failed 8 Dec with an empty answer and never re-run |
| zohelo-data | 3580 | keep | - | operations | OP-29 | package-lock.json still holds glob 7.2.3; alert open |
| zohelo-data | 3541 | merge | #3774 | operations | OP-16 | Gold observations wait for a green platform build |
| zohelo-data | 3261 | close | - | operations | OP-04 | Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51290418159 |
| zohelo-data | 2942 | merge | #3764 | operations | OP-12 | Publisher unreachable: EEA catalogue record kept failing, again 23 Dec |
| zohelo-data | 2731 | keep | - | operations | - | Not built; needs an owner decision (questions Q11) |
| zohelo-data | 2564 | keep | - | data-portal | DP-26 | Three copies identical today, nothing checks it |
| zohelo-data | 1566 | keep | - | operations | OP-33 | Verified 23 Dec: three merge methods allowed, only check required |
| zohelo-data | 1201 | keep | - | operations | - | Container: Gold still matches geography by name (poc_map_geography) |
| zohelo-data | 1125 | keep | - | data-portal | - | Container: no @zohelo/design dependency in portal/app/package.json (questions Q14) |
| zohelo-data | 1124 | keep | - | data-portal | - | Container: no runs.json or Runs page in code (questions Q9) |
| zohelo-data | 1123 | keep | - | data-portal | DP-18 | Container: panel lists upstream and downstream; no graph (questions Q10) |
| zohelo-data | 1121 | keep | - | operations | - | Container: ops/usage_report.py does not exist (questions Q14) |
| zohelo-data | 1117 | keep | - | operations | OP-33 | Container: SECURITY.md, gitleaks allowlist and copyright done; squash-only and required checks open (#1566) |
| zohelo-data | 1110 | keep | - | operations | - | Container: unit checks per KPI not shown to exist; not proven done |
| zohelo-data | 1109 | keep | - | operations | - | Container: no audit table in docs/quality.md (questions Q14) |
| zohelo-data | 1082 | keep | - | data-portal | - | Container for #1125 |
| zohelo-data | 1080 | keep | - | operations | - | Container for #1121 |
| zohelo-data | 1078 | keep | - | operations | OP-33 | Container: open through #1117 and #1566 |
| zohelo-data | 1070 | keep | - | operations | OP-10 | Container: release_calendar.csv holds only NBP releases, so not done |
| zohelo-data | 1065 | keep | - | documents | PD-07 | Area container |
| zohelo-data | 1064 | keep | - | operations | - | Area container |
| zohelo-data | 1063 | keep | - | data-portal | - | Area container |
| zohelo-data | 926 | rewrite | - | operations | OP-12 | Current failure is bronze.load worker SIGSEGV with fork pools, not the older R2 outage |
| zohelo-data | 324 | keep | - | operations | OP-01 | Source container: 14 days of green scheduled runs not shown |
| zohelo-data | 323 | keep | - | operations | OP-01 | Source container: 14 days of green scheduled runs not shown |
| zohelo-data | 322 | keep | - | operations | OP-01 | Source container: 14 days of green scheduled runs not shown |
| zohelo-data | 321 | keep | - | operations | OP-01 | Source container: 14 days of green scheduled runs not shown |
| zohelo-data | 320 | keep | - | operations | OP-01 | Source container: 14 days of green scheduled runs not shown |
| zohelo-data | 319 | keep | - | operations | OP-01 | Source container: 14 days of green scheduled runs not shown |
| zohelo-data | 318 | keep | - | operations | OP-01 | Source container: 14 days of green scheduled runs not shown |
| zohelo-data | 317 | keep | - | operations | OP-01 | Source container: 14 days of green scheduled runs not shown |
| zohelo-data | 316 | keep | - | operations | OP-01 | Source container: 14 days of green scheduled runs not shown |
