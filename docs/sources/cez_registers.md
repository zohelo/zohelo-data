# Centrum e-Zdrowia registers (`cez_registers`)

**Built (Dec 2026, registers PLS-041, PLS-042, PLS-043; #3499, #3500, #3501).** Route: the daily exports of three
registers of Centrum e-Zdrowia's Platform of Medical Registers, published as resources of dane.gov.pl datasets
(https://dane.gov.pl/pl/dataset/1925 Rejestr Aptek, /397 Rejestr Produktów Leczniczych, /2134 Rejestr Hurtowni
Farmaceutycznych; each a new dated URL every day). The registers' search pages (rejestry.ezdrowie.gov.pl) are not used.

`ingestion/to_landing/cez_registers/` reads the three resource lists once per run from the portal's public API
(`/1.4/datasets/<id>/resources`, sort=id, the listed count checked) and lands, per register, the newest resource of
one format whose URL is not landed yet, through the shared bulk_file pattern, 3 s apart:

| Entity | Dataset | Format | Size (29-30 Nov 2026) | Why this format |
|---|---|---|---|---|
| `pharmacies` | 1925 | XLS (BIFF, one sheet "Rejestr Aptek", 77 text columns) | 32.7 MB, 24,039 records | the CSV and XML resources stopped on 9 Feb 2026 |
| `medicinal_products` | 397 | XML (`produktyLecznicze/produktLeczniczy`) | 74.4 MB, 23,040 products | ATC codes and packages nested; the CSV packs packages into one field |
| `wholesalers` | 2134 | CSV (UTF-8 BOM, `;`, 517 columns) | 2.6 MB, 1,099 records | smallest, same content as XML and XLSX |

Entity = register; version = Last-Modified; restart unit: one file. Each export is the whole register on its day
(the day is in the file name, "..._stan_na_dzien_<date>_<hash>.<ext>"), so older resources are not landed.

Bronze, one table per register, allowlisted fields only, values as text, the register's day from the file name
(`state_date`), a file whose kept columns are missing or repeated, or with a row of another width, another sheet or
root, or no day in its name, is rejected (`bronze.cez_registers_rejected_files`):

- `bronze.cez_registers_pharmacies`: id, status, type, opening date, permit kind, issue, withdrawal and expiry dates,
  issuing authority, voivodeship, powiat, gmina, locality, TERC, SIMC, mail order. **Never read:** the pharmacy's
  name (it can carry the owner's name), street, building and flat number, postcode, post office, phone, fax, e-mail,
  web addresses, every manager, deputy manager and owner column (names, licence numbers, NIP, REGON, KRS, addresses),
  opening hours, permit numbers, change records, scope of activity.
- `bronze.cez_registers_products`: id, product name, common name, type (human, veterinary), form, strength,
  authorisation holder (companies), procedure, authorisation number, validity, legal basis, animal-use ban, ATC codes
  (in document order, joined with `|`). Not read yet: routes, active substances, packages (88,783 on 29 Nov 2026,
  with GTIN and availability category), manufacturers, leaflets.
- `bronze.cez_registers_wholesalers`: id, status, type (wholesaler, consignment or customs warehouse), locality,
  voivodeship, powiat, gmina, SIMC, TERC, permit issue, withdrawal and expiry dates. **Never read:** the name (223 of
  1,099 have one; it can carry a person's name), street, building and flat number, postcode, post office, every owner
  column, case signatures, permit numbers, change records, the 60 scope flags and free text.

Silver `silver.cez_pharmacies` (grain pharmacy_id), `silver.cez_medicinal_products` (product_id, ATC codes as a
list) and `silver.cez_wholesalers` (wholesaler_id): every status, codes and dates as published (an empty field is
null, never 0), the voivodeship's TERYT code from its printed name (spelt in upper, lower and title case, with a
hyphen or a space), and for pharmacies the powiat key (voivodeship code | normalised powiat name).

Gold: block model `poc_build_cez_registers` (`macros/sources/cez_registers.sql`), frequency D, one date per register =
its export day (an entity snapshot, as GLEIF and NID):

- `pharmacies`: `cez_registers:pharmacies:facilities:active_pharmacies`, status AKTYWNA, total and by type; Poland,
  voivodeship and powiat (the printed powiat name matched within its voivodeship to the TERYT names of
  dim_geography; 13,676 of 13,677 active pharmacies matched in Dev probe 46594684256, TERC is filled for about half
  only and is not used for areas);
- `medicinal_products`: `cez_registers:medicinal_products:medicinal_products:listed`, every product, total and, one at
  a time, by product type, procedure type and ATC group (anatomical main group, `Q` + group for veterinary codes,
  `_Z` none); a product with codes in two groups counts in each, so the groups do not add up; Poland;
- `wholesalers`: `cez_registers:wholesalers:facilities:active_wholesalers`, status Aktywna, total and by type; Poland
  and voivodeship.

Gold entity tables, the registers' Gold coverage (docs/gold-coverage.md rule 8): every loaded record is in Gold, one
row per Silver row, keyed by the register's own id, every Silver attribute as published, every status (the build
stage counts only active records); no observation is invented. `gold.cez_pharmacy` (pharmacy_id; `voivodeship_key`
and `powiat_key` by the build stage's rule, `_X` with the source code kept when the map does not hold it),
`gold.cez_medicinal_product` (product_id; national, no territory key) and `gold.cez_wholesaler` (wholesaler_id;
`voivodeship_key`, and `powiat_key` from the printed powiat name normalised as for pharmacies, `_Z` when empty). Left
out: a gmina key (TERC is filled for about half of the records; kept as published text), and what Bronze never loads
(names, streets, contacts, owners and managers of pharmacies and wholesalers; routes, substances, packages and
manufacturers of products). Dev trial 46697794376 (1 Dec 2026, Silver built from production Bronze): rows equal Silver
(24,039 / 23,040 / 1,099), 0 duplicate ids, 0 nulls in key columns; every voivodeship mapped; powiats 24,030
pharmacies and all 1,099 wholesalers matched, 9 inactive pharmacies keep the former powiat name "jeleniogórski" (now
karkonoski) and stay `_X`; active counts per voivodeship, powiat and Poland equal the build stage.

Draft KPIs `active_pharmacies`, `medicinal_products_registered`, `active_pharmaceutical_wholesalers` (no metrics models
yet; per 10,000 residents needs the population join).

Dev trial 46598429049 (final code): 3 files, 109.8 MB, in 234 s, the second Landing run downloaded nothing; Bronze
24,039 + 23,040 + 1,099 rows, 0 rejected, the second load appended nothing; Silver 35 yml tests and the four data
tests pass; Gold 1,911 rows (pharmacies 1,837 over Poland, 16 voivodeships and 380 powiats; products 40; wholesalers
34), 0 duplicates by series_key x date_key, every area matched. Poland: 13,697 active pharmacies on 30 Nov 2026
(10,938 general pharmacies, 1,103 pharmacy points, 1,091 hospital pharmacy departments; mazowieckie 1,877, Warsaw
671; voivodeships and powiats each add up to 13,697), 23,040 medicinal products on 29 Nov 2026 (20,390 human, 2,650
veterinary; 1,165 without an ATC code of the shape), 364 active wholesalers (all of type Hurtownia).

Schedule: weekly (O46), Thursday 04:23 UTC: three API requests and three downloads (about 110 MB). Refresh full (D32).
Terms: each dane.gov.pl dataset record states CC BY 4.0 (`license_name`, `license_condition_default_cc40`),
attribution "Źródło: Centrum e-Zdrowia, dane.gov.pl" with the dataset title and date; licence key
`cc_by_4_0_cez_registers`, open-conditional.
