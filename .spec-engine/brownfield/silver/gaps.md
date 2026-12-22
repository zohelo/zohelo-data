# Silver: gaps against the proposed mandatory elements (generated, no AI)

Element list: `../mandatory-elements.md`. A check finds the thing in the files; it does not judge whether it covers the right columns.

| # | Element | Checked | Missing |
|---|---|---|---|
| S1 | Has a SQL model | 248 | 0 |
| S2 | Grain checked for duplicates | 248 | 9 |
| S3 | Key columns checked for empty values | 248 | 0 |
| S4 | Carries the raw file's SHA-256 | 248 | 35 |
| S5 | States what one row is | 248 | 29 |
| S6 | Has a row ceiling or is incremental or per entity | 248 | 0 |

## S2. Grain checked for duplicates: 9 missing

`dbw_observations`, `eurostat_codes`, `eurostat_dimensions`, `eurostat_observations`, `opendata_locations`, `opendata_organizations`, `opendata_people`, `prg_units`, `wdi_observations`

## S4. Carries the raw file's SHA-256: 35 missing

`eurostat_codes`, `gtfs_gdansk_routes`, `gtfs_gdansk_service_days`, `gtfs_gdansk_stops`, `gtfs_krakow_routes`, `gtfs_krakow_service_days`, `gtfs_krakow_stops`, `gtfs_poznan_routes`, `gtfs_poznan_service_days`, `gtfs_poznan_stops`, `gtfs_wroclaw_routes`, `gtfs_wroclaw_service_days`, `gtfs_wroclaw_stops`, `gus_culture_participation_tables`, `gus_culture_tables`, `gus_nsp2021_tables`, `gus_psr2020_matrix`, `gus_psr2020_tables`, `gus_tourism_tables`, `mrpips_social_assistance_tables`, `nfz_contracts_providers`, `nfz_waiting_times_providers`, `nfz_waiting_times_queues`, `pig_midas_mining_areas`, `pig_midas_mining_terrains`, `ulc_airports_airports`, `unctad_commodity_prices`, `unctad_digital_services_trade`, `unctad_fdi_flows_stock`, `unctad_liner_shipping_connectivity`, `unctad_merchandise_trade`, `unctad_merchant_fleet`, `unctad_port_calls`, `unctad_seaborne_trade`, `unctad_services_trade`

## S5. States what one row is: 29 missing

`bdl_units`, `bdl_variables`, `biala_lista_masks`, `dbw_observations`, `eurostat_dimensions`, `eurostat_observations`, `gleif_reporting_exceptions`, `ids_series`, `opendata_locations`, `opendata_organizations`, `opendata_people`, `prg_units`, `releases`, `teryt_simc`, `teryt_terc`, `topic_attention`, `topic_volume`, `unctad_commodity_prices`, `unctad_digital_services_trade`, `unctad_fdi_flows_stock`, `unctad_liner_shipping_connectivity`, `unctad_merchandise_trade`, `unctad_merchant_fleet`, `unctad_port_calls`, `unctad_seaborne_trade`, `unctad_services_trade`, `wdi_countries`, `wdi_indicators`, `wgi_indicators`
