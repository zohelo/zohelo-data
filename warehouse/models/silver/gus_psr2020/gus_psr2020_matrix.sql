{# GUS Powszechny Spis Rolny 2020 (register PLS-006), part 1 of "Charakterystyka gospodarstw rolnych w 2020 r."
   (entity charakterystyka_cz1): the characteristics matrices TABL. 3 to 9, 11 and 12, Poland, census 2020, from the
   newest copy of the workbook (bronze.gus_psr2020_cells; #2922). Rows are characteristics of the holdings (general
   information, land use and sown area, crops, livestock, tractors and machines, plant protection, fertilisation,
   household income, labour), columns a breakdown of the holdings. Read by warehouse/macros/gus_matrix.sql: items by
   their labels and headings, never by row position; the columns by their header text.
   Grain: table_code x scope_code x unit_code x item_path x group_code x period_year (rows with ambiguous = true
   repeat a path and are not loaded to Gold).
   group_code: '_T' the table's total column, else 'dimension=code[,dimension=code]' (the breakdown of the column):
   - tabl_03 by area group of agricultural land (up to 1 ha, over 1 ha), tabl_04 holdings over 1 ha by area group,
     tabl_06 organic holdings by area group: area_group
   - tabl_05 by type of activity: activity (agricultural only, agricultural and other)
   - tabl_07 private farms by the main income source of the holder's household: income_source
   - tabl_08 private farms by destination of the final agricultural production: production (for sale, of which
     exclusively or mainly for sale, only for self-consumption; no total column)
   - tabl_09 by sex and age of the manager: sex (M, F) and age_group
   - tabl_11 by economic size class (standard output, thousand euro): economic_size
   - tabl_12 by farm type: farm_type
   scope_code: 'all' or 'private_farms' (TABL. 3, 4, 5, 11 and 12 are printed for all holdings and again, on the
   '(dok.)' sheet, for private farms; TABL. 7 and 8 cover private farms only, TABL. 6 and 9 all holdings).
   Left out: TABL. 2 (basic data 2010 and 2020: a short list with units inside the labels and its English labels on
   separate rows; its 2020 figures repeat TABL. 3, 11 and 12) and TABL. 10 (labour input by area group: rows are
   area groups, a second block in percentages) are not characteristics matrices; TABL. 1 is in
   gus_psr2020_tables. #}
{%- set area_1 = [['_T', '^Ogółem'], ['area_group=le_1', '\\| do 1 h'], ['area_group=gt_1', '\\| powyżej 1 ha']] %}
{%- set area_4 = [['_T', '^Ogółem']] %}
{%- set groups_4 = [
    ['1_2', '1 - 2'], ['2_3', '2 - 3'], ['3_5', '3 - 5'], ['5_10', '5 - 10'], ['10_15', '10 - 15'],
    ['15_20', '15 - 20'], ['20_30', '20 - 30'], ['30_50', '30 - 50'], ['50_100', '50 - 100'],
] %}
{%- for g in groups_4 %}{% set _ = area_4.append(['area_group=' ~ g[0], '\\| ' ~ g[1] ~ '$']) %}{% endfor %}
{%- set _ = area_4.append(['area_group=ge_100', '\\| 100 i więcej']) %}
{%- set area_6 = [['_T', '^Ogółem']] %}
{%- set groups_6 = [
    ['0_2', '0 - 2'], ['2_5', '2 - 5'], ['5_10', '5 - 10'], ['10_20', '10 - 20'], ['20_50', '20 - 50'],
] %}
{%- for g in groups_6 %}{% set _ = area_6.append(['area_group=' ~ g[0], '\\| ' ~ g[1] ~ '$']) %}{% endfor %}
{%- set _ = area_6.append(['area_group=ge_50', '\\| 50 i więcej']) %}
{%- set economic = [['_T', '^Ogółem']] %}
{%- set classes = [
    ['0_2', '0 - 2'], ['2_4', '2 - 4'], ['4_8', '4 - 8'], ['8_15', '8 - 15'], ['15_25', '15 - 25'],
    ['25_50', '25 - 50'], ['50_100', '50 - 100'], ['100_500', '100 - 500'], ['500_1000', '500 - 1000'],
] %}
{%- for g in classes %}{% set _ = economic.append(['economic_size=' ~ g[0], '\\| ' ~ g[1] ~ '$']) %}{% endfor %}
{%- set _ = economic.append(['economic_size=ge_1000', '\\| 1000 i więcej']) %}
{%- set sex_age = [
    ['_T', '^Ogółem'],
    ['age_group=lt_40', '\\| razem total \\| poniżej 40 lat'],
    ['age_group=40_64', '\\| razem total \\| 40 - 64$'],
    ['age_group=ge_65', '\\| razem total \\| 65 lat i więcej'],
    ['sex=M', '\\| mężczyźni men \\| razem total$'],
    ['sex=M,age_group=lt_40', '\\| mężczyźni men \\| poniżej 40 lat'],
    ['sex=M,age_group=40_64', '\\| mężczyźni men \\| 40 - 64$'],
    ['sex=M,age_group=ge_65', '\\| mężczyźni men \\| 65 lat i więcej'],
    ['sex=F', '\\| kobiety women \\| razem total$'],
    ['sex=F,age_group=lt_40', '\\| kobiety women \\| poniżej 40 lat'],
    ['sex=F,age_group=40_64', '\\| kobiety women \\| 40 - 64$'],
    ['sex=F,age_group=ge_65', '\\| kobiety women \\| 65 lat i więcej'],
] %}
{%- set specs = [
    {'table': 'tabl_03', 'title': '^TABL\\. ?3\\. ', 'columns': area_1},
    {'table': 'tabl_04', 'title': '^TABL\\. ?4\\. ', 'columns': area_4},
    {'table': 'tabl_05', 'title': '^TABL\\. ?5\\. ', 'columns': [
        ['_T', '^Ogółem'], ['activity=agricultural_only', '\\| wyłącznie działalność rolniczą'],
        ['activity=agricultural_and_other', '\\| działalność rolniczą i inną']]},
    {'table': 'tabl_06', 'title': '^TABL\\. ?6\\. ', 'columns': area_6},
    {'table': 'tabl_07', 'title': '^TABL\\. ?7\\. ', 'scope': 'private_farms', 'columns': [
        ['_T', '^Ogółem'],
        ['income_source=agricultural', 'stanowiły dochody z: .* \\| działalności rolniczej agricultural activity$'],
        ['income_source=agricultural_and_hired_work', '\\| działalności rolniczej i pracy najemnej'],
        ['income_source=hired_work', '\\| pracy najemnej contract work$'],
        ['income_source=hired_work_and_agricultural', '\\| pracy najemnej i działa'],
        ['income_source=non_agricultural', '\\| działalności pozarolniczej'],
        ['income_source=pensions', '\\| emerytury i renty'],
        ['income_source=other_unearned', '\\| niezarobkowych źródeł'],
        ['income_source=other_households', '^Gospodarstwa pozostałe']]},
    {'table': 'tabl_08', 'title': '^TABL\\. ?8\\. ', 'scope': 'private_farms', 'columns': [
        ['production=for_sale', '\\| na sprzedaż .*\\| razem total$'],
        ['production=mainly_for_sale', '\\| na sprzedaż .*\\| w tym wyłącznie i głównie'],
        ['production=self_consumption_only', '\\| wyłącznie na samo- ?zaopatrzenie']]},
    {'table': 'tabl_09', 'title': '^TABL\\. ?9\\. ', 'scope': 'all', 'columns': sex_age},
    {'table': 'tabl_11', 'title': '^TABL\\. ?11\\. ?', 'columns': economic},
    {'table': 'tabl_12', 'title': '^TABL\\. ?12\\. ', 'columns': [
        ['_T', '^Ogółem'], ['farm_type=field_crops', '\\| specjalizujące się w uprawach polowych'],
        ['farm_type=horticulture', '\\| specjalizujące się w uprawach ogrodniczych'],
        ['farm_type=permanent_crops', '\\| specjalizujące się w uprawach trwałych'],
        ['farm_type=grazing_livestock', '\\| specjalizujące się w chowie zwierząt żywionych paszami objęto'],
        ['farm_type=granivores', '\\| specjalizujące się w chowie zwierząt żywionych paszami treści'],
        ['farm_type=mixed_crops', '\\| mieszane - różne uprawy mixed'],
        ['farm_type=mixed_livestock', '\\| mieszane - różne zwierzęta'],
        ['farm_type=mixed_crops_livestock', '\\| mieszane - różne uprawy ?i zwierzęta'],
        ['farm_type=non_classified', '\\| nie-sklasyfikowane']]},
] %}
{%- for s in specs %}{% set _ = s.update({'period': 2020}) %}{% endfor %}
select * from ({{ gus_matrix_values(source('gus_psr2020', 'gus_psr2020_cells'), specs) }})
