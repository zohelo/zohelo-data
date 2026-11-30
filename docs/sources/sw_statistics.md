# Prison Service monthly statistics (`sw_statistics`)

**Built (30 Nov 2026, register PLG-032, #3428).** The Central Board of the Prison Service (Centralny Zarząd Służby
Więziennej) publishes a monthly statistical information ("Informacja statystyczna", tables 1-42: persons held,
capacity and occupancy, units, employment, foreigners, events) as one .xlsx workbook a month, linked from
https://sw.gov.pl/strona/Statystyka together with quarterly and annual workbooks and PDFs. robots.txt allows the page
and the file folders. There is no API.

Route (`ingestion/to_landing/sw_statistics/`): the listing page's links whose text is a report month ("październik
2026 r.", "wrzesień 2020r."): 74 monthly workbooks from September 2020 to October 2026 on 30 Nov 2026, plus 12
corrections ("<month> r. korekta tabl. <n>"), each a whole workbook again. Entity = the report month (YYYY-MM); a
month's file is its correction when there is one, else its workbook. Two corrections of one month, or a month name in
another link shape, fail Landing (nothing is guessed). Version = Last-Modified. A month already landed from the same
address is not downloaded again; a new address (a correction or a re-upload) is downloaded and lands only when its
SHA-256 changed. One request at a time, 3 s apart; restart unit one file. Monthly run on the 21st (the October 2026
workbook appeared on 16 November).

**TLS.** The server sends its certificate without the issuing intermediate (Certum OV TLS G2 R39 CA), so Python
cannot build the chain ("unable to verify the first certificate"). The intermediate as Certum publishes it at the
address in the certificate's Authority Information Access field is pinned in the module (SHA-256 fingerprint
F5:4C:E2:1E:...:9C:4C, valid to 2039, issued by Certum Trusted Root CA of certifi's bundle) and given to requests next
to certifi's roots; chain and host name are verified as usual (Dev probe 46467843365). If Certum or the site changes
the chain, Landing fails with a certificate error: fetch the new intermediate from the AIA address and replace it.

Bronze `bronze.sw_statistics_cells`: every non-empty cell of the newest copy of each month (shared workbook decoder,
`ingestion/common/xlsx_cells.py`). Silver `silver.sw_statistics_monthly`: tables 1, 2 and 4, each found by its title
in cell A1 of a sheet (never by sheet position), values by row label and column header; the value column is the one
whose date is the last day of the report month:

| table | what | breakdowns |
|---|---|---|
| 1 | persons held: total, pre-trial detainees, convicted, punished (petty offences) | of which women |
| 2 | persons held by prison-service district: total, pre-trial, convicted, punished | district (15 in 2020-2021, 11 later; not voivodeships) |
| 4 | capacity (registered, out of use, actual, residential and other wards), persons held, occupancy rate in % | – |

Tests: the grain; every month gives table 1 whole and the core rows of table 4; table 2's total equals table 1's and
its districts add up to it; every month in Bronze yields Silver rows. A dash has no value; empty cells are no rows.

Gold block `monthly` (`poc_build_sw_statistics`, Poland, frequency M, date = first day of the report month; every
value is a stock on the month's last day), registered in `warehouse/macros/sources/sw_statistics.sql`; districts and
women are breakdowns. KPIs `prison_population` (table 1 total) and `prison_occupancy_rate` (table 4, residential
wards), both draft. Eurostat `crim_pris_cap` (GL-001) holds the annual figures for Poland.

Left out: tables 3 and 5-42 (in Bronze, not modelled), the previous-month column of each workbook (that month's own
workbook gives it), the quarterly and annual workbooks, the PDFs.

Dev trial 46475914298 (30 Nov 2026): 74 files, 76.5 MB, in 473 s, and a second run downloaded nothing; 525,569 Bronze
cells, 0 rejected, a second load appended nothing; Silver and Gold 5,283 rows (table 1: 592, table 2: 3,808, table 4:
883), 20 measures, 84 series, 0 duplicates by series_key x date_key, no zero values. Poland, October 2026: 70,191
persons held (3,805 women), registered capacity 88,187 places, residential wards 83.8 % occupied. Known gap, as
published: the October 2021 workbook dates its capacity column 31.10.2010, so that month has no capacity rows.

Licence: `unresolved`, internal. The footer of every sw.gov.pl page reads "Treści tekstowe publikowane w serwisie (z
wyłączeniem treści audiowizualnych) są udostępniane na licencji Creative Commons: uznanie autorstwa – na tych samych
warunkach 4.0 (CC BY-SA 4.0). © Służba Więzienna · Wszelkie prawa zastrzeżone." It names the pages' text content and
does not say whether the attached workbooks are covered (register PLG-032).
