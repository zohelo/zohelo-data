{# GUS Powszechny Spis Rolny 2020 (register PLS-006): curated tables of the census publications, Poland and the 16
   voivodeships, from the newest copy of each workbook (bronze.gus_psr2020_cells). Grain: table_code x measure_code x
   area_name x group_code x period_year (census years 2010 and 2020).
   Tables are found by title, column header and (annex) sheet name (macro gus_table_values,
   warehouse/macros/gus_tables.sql).
   "Charakterystyka gospodarstw rolnych w 2020 r.", part 2 (entity charakterystyka_cz2, tables by voivodeship):
   - farms: TABL. 13 "Gospodarstwa rolne w latach 2010 i 2020 według województw", block "w liczbach
     bezwzględnych", columns 2010 | ogółem and 2020 | ogółem (agricultural holdings)
   - land: TABL. 18 "Użytkowanie gruntów według województw", block Ogółem: Użytki rolne | razem (agricultural
     land, ha)
   - average_area: TABL. 20 "Średnia powierzchnia użytków rolnych w gospodarstwach", block Ogółem: Ogółem (ha per
     holding)
   - livestock: TABL. 24 "Pogłowie zwierząt gospodarskich według województw", block Ogółem: Bydło | ogółem and
     Świnie | ogółem (heads)
   Part 1 (entity charakterystyka_cz1, national tables; #2922):
   - area_groups: TABL. 1 "Gospodarstwa rolne w latach 2010 i 2020 według grup obszarowych użytków rolnych",
     Poland, rows = area groups of agricultural land under the year rows 2010 and 2020 (group_code; '_T' the total
     row), columns "w liczbach bezwzględnych" (holdings) and "w hektarach" (agricultural land, ha); the percentage
     columns are derived and left out
   "Raport z wyników" table annex (entity raport_aneks, .xls; #2922): the voivodeship tables, Poland and the 16
   voivodeships under the year rows 2010 and 2020, values as printed (in thousands where the table says so); the
   breakdown printed across the columns is group_code ('_T' the table's total column):
   - report_holdings_activity: Tabl. 4, holdings by type of agricultural activity (thousands)
   - report_area_activity: Tabl. 6, average agricultural land per holding by type of activity (ha)
   - report_holdings_area_group: Tabl. 7, holdings by area group of agricultural land (thousands; the total
     column is Tabl. 4's)
   - report_land_use: Tabl. 12, land use (thousand ha)
   - report_sown_area: Tabl. 17, sown area of selected crops (thousand ha)
   - report_livestock: Tabl. 22, livestock (thousand heads)
   - report_livestock_density: Tabl. 24, livestock per 100 ha of agricultural land (heads)
   - report_fertilisers: Tabl. 26, mineral and lime fertilisers in pure component (thousand tonnes)
   - report_fertilisers_per_ha: Tabl. 27, the same per 1 ha of agricultural land (kg)
   - report_machines_count: Tabl. 31, tractors and machines (thousand pieces)
   - report_machines: Tabl. 32, tractors and machines per 100 holdings
   - report_household_income: Tabl. 34, households with a holding user by source of income (thousands)
   The annex's structure tables (Tabl. 5, 8, 13, 18, 23: shares of the counts above) are left out; its national
   tables are in gus_psr2020_matrix (docs/sources/gus_psr2020.md). Values as published. #}
{% set specs = [
    {'table': 'farms', 'title': 'TABL\\. 13\\. GOSPODARSTWA ROLNE W LATACH 2010 i 2020', 'measure': 'farms',
     'header': '(^|\\| )2020 \\| ogółem', 'unit': 'farms', 'period': 2020, 'block': 'w liczbach bezwzględnych'},
    {'table': 'farms', 'title': 'TABL\\. 13\\. GOSPODARSTWA ROLNE W LATACH 2010 i 2020', 'measure': 'farms',
     'header': '(^|\\| )2010 \\| ogółem', 'unit': 'farms', 'period': 2010, 'block': 'w liczbach bezwzględnych'},
    {'table': 'land', 'title': 'TABL\\. 18\\. UŻYTKOWANIE GRUNTÓW WEDŁUG WOJEWÓDZTW',
     'measure': 'agricultural_land',
     'header': '(^|\\| )Użytki rolne Agricultural land \\| razem', 'unit': 'ha', 'period': 2020, 'block': '^Ogółem'},
    {'table': 'average_area', 'title': 'TABL\\. 20\\. ŚREDNIA POWIERZCHNIA UŻYTKÓW ROLNYCH',
     'measure': 'average_agricultural_land', 'header': '(^|\\| )Ogółem Total( \\||$)', 'unit': 'ha_per_holding', 'period': 2020,
     'block': '^Ogółem'},
    {'table': 'livestock', 'title': 'TABL\\. 24\\. POGŁOWIE ZWIERZĄT GOSPODARSKICH', 'measure': 'cattle',
     'header': '(^|\\| )Bydło Cattle \\| ogółem', 'unit': 'heads', 'period': 2020, 'block': '^Ogółem'},
    {'table': 'livestock', 'title': 'TABL\\. 24\\. POGŁOWIE ZWIERZĄT GOSPODARSKICH', 'measure': 'pigs',
     'header': '(^|\\| )Świnie Pigs \\| ogółem', 'unit': 'heads', 'period': 2020, 'block': '^Ogółem'},
] %}
{#- Annex tables: [table, number, sheet prefix, measure, unit, [[header regex, group], ...]]; an empty group is the
    table's total column. Each column becomes one spec with year_rows (period from the year row above the areas). #}
{%- set animals = [
    ['^Bydło \\| ogółem', 'cattle'], ['^Bydło \\| w tym krowy$', 'cows'], ['^Świnie \\| ogółem$', 'pigs'],
    ['^Świnie \\| w tym lochy$', 'sows'], ['^Drób \\| ogółem$', 'poultry'],
    ['^Drób \\| w tym kury nioski$', 'laying_hens'],
] %}
{%- set fertilisers = [
    ['^Nawozy mineralne \\| ogółem', 'mineral'], ['^Nawozy mineralne \\| azotowe$', 'nitrogen'],
    ['^Nawozy mineralne \\| fosforowe$', 'phosphorus'], ['^Nawozy mineralne \\| potasowe$', 'potassium'],
    ['^Nawozy wapniowe$', 'lime'],
] %}
{%- set activities = [
    ['^Ogółem', ''], ['wyłącznie produkcję roślinną', 'crop_only'],
    ['wyłącznie produkcję zwierzęcą', 'livestock_only'],
    ['\\| produkcję roślinną i zwierzęcą', 'crop_and_livestock'],
] %}
{%- set machines = [
    ['^Ciągniki', 'tractors'], ['^Kombajny \\| zbożowe$', 'combine_harvesters'],
    ['^Kombajny \\| buraczane$', 'beet_harvesters'], ['^Kombajny \\| ziemnia-?czane$', 'potato_harvesters'],
    ['^Siloso-?kombajny$', 'forage_harvesters'], ['^Opryski-?wacze polowe$', 'field_sprayers'],
    ['^Opryski-?wacze sado-?wnicze$', 'orchard_sprayers'],
] %}
{%- set annex = [
    ['report_holdings_activity', 4, 'LG', 'holdings', 'thousand_farms', activities],
    ['report_area_activity', 6, 'Srednia', 'average_agricultural_land', 'ha_per_holding', activities],
    ['report_holdings_area_group', 7, 'LG', 'holdings', 'thousand_farms', [
        ['\\| 0-1$', '0_1'], ['\\| 1- ?2$', '1_2'], ['\\| 2-3$', '2_3'], ['\\| 3-5$', '3_5'], ['\\| 5-7$', '5_7'],
        ['\\| 7-10$', '7_10'], ['\\| 10-15$', '10_15'], ['\\| 15-20$', '15_20'], ['\\| 20-30$', '20_30'],
        ['\\| 30-50$', '30_50'], ['\\| 50-100$', '50_100'], ['\\| 100 i więcej$', '100_plus'],
    ]],
    ['report_land_use', 12, 'UG', 'land_area', 'thousand_ha', [
        ['^Powierzchnia ogółem', ''], ['^Użytki \\| razem$', 'agricultural_land'],
        ['w dobrej kulturze rolnej \\| razem$', 'agricultural_land_good_condition'], ['\\| zasiewy$', 'sown'],
        ['\\| grunty ugorowane$', 'fallow'], ['\\| uprawy trwałe$', 'permanent_crops'],
        ['\\| łąki trwałe$', 'permanent_meadows'], ['\\| pastwiska trwałe$', 'permanent_pastures'],
        ['^rolne \\| pozostałe$', 'agricultural_land_other'], ['^Lasy i grunty leśne$', 'forest'],
        ['^Pozostałe grunty$', 'other_land'],
    ]],
    ['report_sown_area', 17, 'PZ', 'sown_area', 'thousand_ha', [
        ['^Powierzchnia zasiewów ogółem', ''], ['\\| zboża \\| ogółem$', 'cereals'],
        ['\\| w tym podsta-?wowe$', 'cereals_basic'], ['\\| ziemniaki$', 'potatoes'],
        ['\\| buraki cukrowe$', 'sugar_beet'], ['\\| rzepak i rzepik$', 'rapeseed'],
        ['\\| warzywa gruntowe$', 'field_vegetables'],
    ]],
    ['report_livestock', 22, 'ZW', 'livestock', 'thousand_heads', animals],
    ['report_livestock_density', 24, 'ZW', 'livestock_per_100_ha', 'heads_per_100_ha', animals],
    ['report_fertilisers', 26, 'NA', 'fertiliser_use', 'thousand_tonnes', fertilisers],
    ['report_fertilisers_per_ha', 27, 'NA', 'fertiliser_use_per_ha', 'kg_per_ha', fertilisers],
    ['report_machines_count', 31, 'MA', 'machines', 'thousand_pieces', machines],
    ['report_machines', 32, 'MA', 'machines_per_100_holdings', 'units_per_100_farms', machines],
    ['report_household_income', 34, 'SD', 'households_with_holder', 'thousand_households', [
        ['\\| działalności rolniczej( \\| w tysiącach)?$', 'agricultural_activity'],
        ['\\| działalności pozarolniczej$', 'non_agricultural_activity'], ['\\| pracy najemnej$', 'hired_work'],
        ['\\| emerytury i renty', 'pensions'], ['\\| (niezarobkowych|pozostałych|innych)', 'other_unearned'],
    ]],
] %}
{%- for t in annex %}{% for c in t[5] %}
{%- set _ = specs.append({
    'table': t[0], 'title': '^Tabl\\. ?' ~ t[1] ~ '\\.', 'sheet': '^Tabl_' ~ t[1] ~ '_' ~ t[2], 'measure': t[3],
    'header': c[0], 'unit': t[4], 'year_rows': true, 'group': c[1]
}) %}
{%- endfor %}{% endfor %}
{#- Part 1, TABL. 1: Poland by area group of agricultural land (rows), holdings and agricultural land (columns). #}
{%- set area_groups = [
    ['_T', '^O ?g ?ó ?ł ?e ?m'], ['le_1', '^do 1 ha'], ['gt_1', '^powyżej 1 ha'], ['1_2', '^1 - 2 ha$'],
    ['2_3', '^2 - 3$'], ['3_5', '^3 - 5$'], ['5_10', '^5 - 10$'], ['10_15', '^10 - 15$'], ['15_20', '^15 - 20$'],
    ['20_30', '^20 - 30$'], ['30_50', '^30 - 50$'], ['50_100', '^50 - 100$'], ['100_200', '^100 - 200$'],
    ['200_300', '^200 - 300$'], ['300_500', '^300 - 500$'], ['500_1000', '^500 - 1000$'], ['ge_1000', '^1000 ha'],
] %}
{%- for m in [['farms_area_group', 'farms', 'w liczbach bezwzględnych'], ['agricultural_land_area_group', 'ha',
    '\\| w hektarach']] %}
{%- set _ = specs.append({
    'table': 'area_groups', 'title': 'TABL\\. 1\\. GOSPODARSTWA ROLNE W LATACH 2010 i 2020 WEDŁUG GRUP',
    'measure': m[0], 'header': m[2], 'unit': m[1], 'year_rows': true, 'groups': area_groups
}) %}
{%- endfor %}
select * from ({{ gus_table_values(source('gus_psr2020', 'gus_psr2020_cells'), specs) }})
