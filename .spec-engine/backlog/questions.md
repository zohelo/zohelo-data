# Open questions from the issue audit

## data-sources


### Q1 When the newest file of a latest-only source cannot be loaded, what stays in Bronze?
- A: Keep the last loaded version and warn
- B: Keep the last loaded version and fail the run
- C: Delete it, as today
- Blocks: ticket latest-only-keeps-last-good-version, BR-09
- Recommendation: A. The data stays and one bad file does not stop the other entities.

### Q2 Companies House: a few CSV lines have the wrong number of fields. What should Landing do?
- A: Drop those lines, count them, refuse the file above 10 bad lines
- B: Keep refusing the whole file, as today
- C: Park the source until the publisher fixes the file
- Blocks: companies_house Landing (alert #3673; line 23958 has 52 fields, header 55)
- Recommendation: A. A dropped line cannot leak a personal field, unlike a repaired one.

### Q3 Unemployment statistics: robots.txt closes the page we read. How do we get the files?
- A: You download them and use a manual drop
- B: Ask the ministry for permission or another address
- C: Park the source
- Blocks: mrpips_unemployment (#3789)
- Recommendation: A now, and B in parallel.

### Q4 Prison Service statistics: sw.gov.pl fails TLS verification. What do we do?
- A: Add the missing intermediate certificate and keep full verification
- B: Use a manual drop
- C: Park the source
- Blocks: sw_statistics (#3791)
- Recommendation: A, after checking that the fault is a missing intermediate (not checked yet). B if it is anything else.

### Q5 Some hosts time out or keep failing from GitHub runners (KNF, PZH, UNECE, Geoportal). What is the rule?
- A: Keep the weekly schedule; after 4 failed weeks switch to manual drop
- B: Switch to manual drop now
- C: Park them without a schedule
- Blocks: knf_*, pzh_epimeld, unece, gugik_* (alerts #3771, #3693, #3772, #3773, #3769)
- Recommendation: A. UNECE and Geoportal may be temporary; EEA was not seen failing on 22-23 Dec.

### Q6 Archive retention only reports and deletes nothing (147 of 148 sources). Should it delete?
- A: Keep report only
- B: Delete for sources whose retention has been checked in one report run
- C: Delete for all sources
- Blocks: storage growth; BR-20
- Recommendation: A until a report shows the size. Deletion cannot be undone.

### Q7 Do you still want one page per source in the data portal (rows, last write, freshness, last run)?
- A: Yes, keep the 9 release deliverables
- B: Replace them with one catalogue page for all sources
- C: No, drop them
- Blocks: #1193, #1187, #1180, #1173, #1168, #1161, #1155, #1148, #1136
- Recommendation: B. One generated page covers every source without per-source work.

### Q8 Do you still want the demo datasets (family K)?
- A: Yes, keep them for later
- B: Drop them and close #1195 and #1058
- C: Start them now
- Blocks: #1195, #1058
- Recommendation: B, unless the portfolio use is still planned.

### Q9 GUS BDL inspect cannot compare all subgroups in one run. What proves the load is complete?
- A: Every listed subgroup has a file in Landing (count only)
- B: Inspect checks in parts over several runs until all are compared
- C: Keep waiting for one run with missing 0
- Blocks: #1588, then #1589
- Recommendation: A. It shows completeness; freshness is the weekly refresh.

## data-warehouse


### Q1. Publish all KPIs that meet K1 to K6 on zohelo.com (about 201, today 7)?
- A: review the list from the status script, then switch all
- B: switch only the KPIs a website page uses, the rest stay draft
- C: keep status by hand for now
- Blocks: #3733, #1101, #1071, #2515-2517
- Recommendation: A, after the value check in Q8 for the KPIs shown.

### Q2. Publish share-alike (CC BY-SA) series such as UNESCO UIS?
- A: yes, with licence and credit per series
- B: no, leave them out until a page needs them
- C: yes, and licence the whole file CC BY-SA
- Blocks: #2816
- Recommendation: B.

### Q3. How should Eurostat time-of-day values such as 1:35 be kept? Today they become empty.
- A: convert to minutes and mark the unit
- B: keep the text in an extra column, value empty
- C: leave as is
- Blocks: a new Silver ticket; it rewrites Eurostat
- Recommendation: A, at the next planned Eurostat rewrite.

### Q4. Will you upload the two manual files (UTK, CeZ)?
- A: yes, keep the issue open
- B: park both sources and close the issue
- C: close now and open one issue per source
- Blocks: #3661
- Recommendation: B unless a page needs them.

### Q5. Is a data freshness table needed?
- A: build it from the coverage check times
- B: remove it from the published contract
- C: decide when a page needs it
- Blocks: #1099
- Recommendation: C.

### Q6. Is the demo warehouse still wanted?
- A: yes, later
- B: close it
- C: yes, start now
- Blocks: #1085, #1196
- Recommendation: B: it is separate from the public data product.

### Q7. Do you still want lineage and runs pages in the data portal? (A decision card limited the portal to files, SQL and saved queries.)
- A: close the epic
- B: keep only the catalogue of tables
- C: keep all three pages
- Blocks: #1081
- Recommendation: A.

### Q8. When should published values be compared with the publishers?
- A: before more KPIs are published, for those a website shows
- B: all published KPIs later
- C: not needed, the automatic read-back is enough
- Blocks: #1076, #3733
- Recommendation: A.

## data-ops


### Q1. Should a run cancelled by hand use up a catch-up attempt?
- A: no, only failed runs count
- B: yes, as now
- C: no for cancelled by a person, yes for cancelled by the system
Blocks: change to scheduler catch-up (OP-02). Recommendation: A.

### Q2. Should a run cancelled by hand raise an alert?
- A: no alert for runs a person cancelled
- B: alert, as now
- C: one summary alert for all cancellations of a day
Blocks: change to notify_failure (OP-04). Recommendation: A.

### Q3. What happens to sources whose publisher cannot be reached from GitHub runners (KNF, GUGiK, PZH, UNECE, EEA, Sejm, MF white list)? (#3764)
- A: keep the weekly try and one alert per publisher until it recovers
- B: park each one after three failed weeks, with the reason
- C: fetch through another network route that the publisher allows
Blocks: #3764 and the alerts merged into it. Recommendation: A for now, B after three weeks.

### Q4. MRPiPS unemployment pages are now closed by robots.txt (#3789). What next?
- A: park the source with the reason
- B: ask the publisher for permission or another route, park until answered
- C: look for the same figures from another official publisher
Blocks: #3789. Recommendation: B. The closure is not to be bypassed.

### Q5. A company register file has a broken line, so nothing lands (#3673). What should happen?
- A: land the file as published and reject only the broken lines in Bronze, with a count
- B: keep failing until the publisher fixes it
- C: skip up to a small fixed number of broken lines, fail above it
Blocks: #3673. Recommendation: A (Landing keeps files as published).

### Q6. Excel export uses a library with a high severity dependency warning (exceljs through unzipper). What should happen?
- A: remove Excel export; CSV and Parquet stay
- B: replace the library
- C: keep it and record why the risk is accepted
Blocks: an exceljs ticket. Recommendation: A. npm audit also lists three moderate findings; the semver one has a plain fix.

### Q7. Does the portal keep data import from files, web addresses and local folders? (DP-20)
- A: keep
- B: remove
- C: keep local files, remove web addresses
Blocks: DP-20 and any trimming ticket. Recommendation: A.

### Q8. Does the portal keep query history, the data catalog panel and the recovery tab for old review input?
- A: keep history and catalog panel, remove the review tab
- B: keep all three
- C: keep only the catalog panel
Blocks: DP-18, DP-23. Recommendation: A. (Ask as one item each if the answers differ.)

### Q9. Is a Runs page in the portal still wanted? (#1124)
- A: yes, specify it
- B: no, GitHub run pages are enough; close
- C: later
Blocks: #1124. Recommendation: B.

### Q10. Is a lineage graph wanted on top of "Built from" and "Used by" in the catalog panel? (#1123)
- A: yes
- B: no, close
- C: later
Blocks: #1123. Recommendation: B.

### Q11. Are first-release values of headline series to be kept? (#2731)
- A: yes, as a small Gold table appended at publish (an exception to the 16 Oct history rule)
- B: yes, as files in the Archive
- C: no, close
Blocks: #2731. Recommendation: A; every week without it loses history.

### Q12. Is the R2 cost plan finished enough to close? (#3697)
- A: close it; the cap is in force, watch one full cycle
- B: keep open for reading each receipt once per run, not once per job
- C: replace with one ticket after the cycle of 16 Dec to 15 Jan is measured
Blocks: #3697. Recommendation: C.

### Q13. Do the scheduled team roles and sprints in docs/team.md still apply under the new build line?
- A: replace with the build line
- B: keep both
- C: keep only the role standards
Blocks: PD-04, documentation cleanup. Recommendation: A.

### Q14. Are the usage report (#1121), the independent value audit (#1109) and the portal design shell (#1125) still wanted now?
- A: all three
- B: only the usage report
- C: none until the build line runs
Blocks: those three. Recommendation: B. (Split into three questions if the answer differs per item.)
