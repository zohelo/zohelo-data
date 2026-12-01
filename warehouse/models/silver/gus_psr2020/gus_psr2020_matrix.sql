{# GUS Powszechny Spis Rolny 2020 (register PLS-006), the national tables. Part 1 of "Charakterystyka gospodarstw
   rolnych w 2020 r." (entity charakterystyka_cz1): the characteristics matrices TABL. 3 to 9, 11 and 12, Poland,
   census 2020, from the newest copy of the workbook (bronze.gus_psr2020_cells; #2922). Rows are characteristics of
   the holdings (general information, land use and sown area, crops, livestock, tractors and machines, plant
   protection, fertilisation, household income, labour), columns a breakdown of the holdings. Read by
   warehouse/macros/gus_matrix.sql: items by their labels and headings, never by row position; the columns by their
   header text.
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
   Also here (#2922), read by explicit row lists (warehouse/macros/gus_grid.sql, specs below): part 1 TABL. 2
   (basic data 2010 and 2020: units inside the labels, English labels on separate rows) and TABL. 10 (labour input in
   AWU by area group, 2020: rows are area groups, columns private farms by type of labour and legal persons' holdings),
   and the national tables of the "Raport z wyników" annex, 2010 and 2020 (aneks_01, 02, 09, 10, 14, 15, 19, 20, 25,
   28, 29, 33; Poland by area group, type of activity, land use, crop, livestock, fertiliser and machine, with the
   'of which private farms' columns as scope private_farms). Left out: the share blocks and tables (percentages of
   the counts read, derived; annex Tabl. 3, 11, 16, 21, 30) and the annex's voivodeship tables, which are in
   gus_psr2020_tables with TABL. 1 of part 1. #}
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
{#- Part 1 TABL. 2 and 10 and the national tables of the "Raport z wyników" annex (#2922): explicit row lists, read
    by warehouse/macros/gus_grid.sql. Rows are named by their label as printed; the share blocks ('W odsetkach') are
    derived and not read. Group codes as in the matrices; the annex area groups: area_group le_1 'Do 1 ha
    włącznie', gt_1 'Powyżej 1 ha razem', 1_2 ... 50_100, ge_100 '100 ha i więcej'. #}
{%- set years = [
    ['^2010 \\| ogółem', '', 'all', 2010], ['^2010 \\| w tym gospodarstwa indywidualne', '', 'private_farms', 2010],
    ['^2020 \\| ogółem', '', 'all', 2020], ['^2020 \\| w tym gospodarstwa indywidualne', '', 'private_farms', 2020],
] %}
{%- set annex_groups = [
    ['', 'Ogółem'], ['le_1', 'Do 1 ha włącznie'], ['gt_1', 'Powyżej 1 ha razem'], ['1_2', '1-2 ha'], ['2_3', '2-3'],
    ['3_5', '3-5'], ['5_7', '5-7'], ['7_10', '7-10'], ['10_15', '10-15'], ['15_20', '15-20'], ['20_30', '20-30'],
    ['30_50', '30-50'], ['50_100', '50-100'], ['ge_100', '100 ha i więcej'],
] %}
{%- set part1_groups = [
    ['', 'Ogółem'], ['le_1', 'do 1 ha włącznie'], ['gt_1', 'powyżej 1 ha razem'], ['1_2', '1 - 2 ha'], ['2_3', '2 - 3'],
    ['3_5', '3 - 5'], ['5_10', '5 - 10'], ['10_15', '10 - 15'], ['15_20', '15 - 20'], ['20_30', '20 - 30'],
    ['30_50', '30 - 50'], ['50_100', '50 - 100'], ['ge_100', '100 ha i więcej'],
] %}
{#- rows of the tables whose rows are area groups: one item, the area group as the row's breakdown #}
{%- set area_rows = {} %}
{%- for t in [
    ['aneks_01', 'Gospodarstwa rolne', 'Agricultural holdings', annex_groups],
    ['aneks_02', 'Gospodarstwa rolne', 'Agricultural holdings', annex_groups],
    ['aneks_10', 'Użytkowanie gruntów', 'Land use', annex_groups],
    ['aneks_15', 'Powierzchnia zasiewów', 'Sown area', annex_groups],
    ['aneks_20', 'Zwierzęta gospodarskie', 'Livestock', annex_groups],
    ['aneks_29', 'Ciągniki i maszyny rolnicze', 'Tractors and agricultural machines', annex_groups],
    ['aneks_33', 'Gospodarstwa domowe z użytkownikiem gospodarstwa rolnego',
     'Households with an agricultural holding user', annex_groups],
    ['tabl_10', 'Pracujący w gospodarstwach rolnych', 'Employed persons in agricultural holdings', part1_groups],
] %}
{%- set rows = [] %}
{%- for g in t[3] %}
{%- set _ = rows.append([t[1], t[2], '(^| )' ~ g[1] ~ '$', ('area_group=' ~ g[0]) if g[0] else '', '']) %}
{%- endfor %}
{%- set _ = area_rows.update({t[0]: rows}) %}
{%- endfor %}
{#- rows of the tables whose rows are items: [item path as printed, English, label] #}
{%- set item_rows = {} %}
{%- for t in [
    ['aneks_09', [
        ['Powierzchnia gruntów ogółem', 'Total area', 'Powierzchnia gruntów ogółem'],
        ['Użytki rolne razem', 'Agricultural land, total', 'Użytki rolne razem'],
        ['użytki rolne w dobrej kulturze rolnej razem', 'agricultural land in good agricultural condition, total',
         'użytki rolne w dobrej kulturze rolnej razem'],
        ['zasiewy', 'sown area', 'zasiewy'], ['grunty ugorowane', 'fallow land', 'grunty ugorowane'],
        ['ogrody przydomowe', 'kitchen gardens', 'ogrody przydomowe'],
        ['łąki trwałe', 'permanent meadows', 'łąki trwałe'],
        ['pastwiska trwałe', 'permanent pastures', 'pastwiska trwałe'],
        ['uprawy trwałe', 'permanent crops', 'uprawy trwałe'],
        ['uprawy trwałe > w tym sady', 'permanent crops > of which orchards', 'w tym sady'],
        ['użytki rolne pozostałe', 'other agricultural land', 'użytki rolne pozostałe'],
        ['Lasy i grunty leśne', 'Forests and forest land', 'Lasy i grunty leśne'],
        ['Pozostałe grunty', 'Other land', 'Pozostałe grunty'],
    ]],
    ['aneks_14', [
        ['Ogółem', 'Total', 'Ogółem'], ['Zboża ogółem', 'Cereals, total', 'Zboża ogółem'],
        ['Zboża ogółem > w tym podstawowe', 'Cereals, total > of which basic cereals', 'w tym podstawowe'],
        ['Strączkowe jadalne', 'Edible pulses', 'Strączkowe jadalne'],
        ['Przemysłowe', 'Industrial crops', 'Przemysłowe'],
        ['Przemysłowe > rzepak i rzepik', 'Industrial crops > rapeseed and turnip rape', 'rzepak i rzepik'],
        ['Przemysłowe > buraki cukrowe', 'Industrial crops > sugar beet', 'buraki cukrowe'],
        ['Ziemniaki', 'Potatoes', 'Ziemniaki'], ['Warzywa', 'Vegetables', 'Warzywa'],
    ]],
    ['aneks_19_heads', [
        ['Bydło', 'Cattle', 'Bydło'], ['Bydło > w tym krowy', 'Cattle > of which cows', 'w tym krowy'],
        ['Świnie', 'Pigs', 'Świnie'], ['Świnie > w tym lochy', 'Pigs > of which sows', 'w tym lochy'],
        ['Drób', 'Poultry', 'Drób'],
        ['Drób > w tym kury nioski', 'Poultry > of which laying hens', 'w tym kury nioski'],
    ]],
    ['aneks_19_lsu', [['Bydło', 'Cattle', 'Bydło'], ['Świnie', 'Pigs', 'Świnie'], ['Drób', 'Poultry', 'Drób']]],
    ['aneks_25', [
        ['Nawozy mineralne', 'Mineral fertilisers', 'Nawozy mineralne'],
        ['Nawozy mineralne > azotowe', 'Mineral fertilisers > nitrogen', 'azotowe'],
        ['Nawozy mineralne > fosforowe', 'Mineral fertilisers > phosphorus', 'fosforowe'],
        ['Nawozy mineralne > potasowe', 'Mineral fertilisers > potassium', 'potasowe'],
        ['Nawozy wapniowe', 'Lime fertilisers', 'Nawozy wapniowe'],
    ]],
    ['aneks_28', [
        ['Ciągniki ogółem', 'Tractors, total', 'Ciągniki ogółem'],
        ['Ciągniki ogółem > o mocy do 15 kW', 'Tractors > engine power up to 15 kW', 'o mocy do 15 kW'],
        ['Ciągniki ogółem > 15 do 25', 'Tractors > engine power 15 to 25 kW', '15 do 25'],
        ['Ciągniki ogółem > 25 do 40', 'Tractors > engine power 25 to 40 kW', '25 do 40'],
        ['Ciągniki ogółem > 40 do 60', 'Tractors > engine power 40 to 60 kW', '40 do 60'],
        ['Ciągniki ogółem > 60 do 100', 'Tractors > engine power 60 to 100 kW', '60 do 100'],
        ['Ciągniki ogółem > 100 kW i więcej', 'Tractors > engine power 100 kW and more', '100 kW i więcej'],
        ['Kombajny zbożowe', 'Combine harvesters', 'Kombajny zbożowe'],
        ['Kombajny buraczane', 'Sugar beet harvesters', 'Kombajny buraczane'],
        ['Kombajny ziemniaczane', 'Potato harvesters', 'Kombajny ziemniaczane'],
        ['Silosokombajny', 'Forage harvesters', 'Silosokombajny'],
        ['Opryskiwacze polowe', 'Field sprayers', 'Opryskiwacze polowe'],
        ['Opryskiwacze sadownicze', 'Orchard sprayers', 'Opryskiwacze sadownicze'],
    ]],
] %}
{%- set rows = [] %}
{%- for r in t[1] %}{% set _ = rows.append([r[0], r[1], '(^| )' ~ r[2] ~ '$', '', '']) %}{% endfor %}
{%- set _ = item_rows.update({t[0]: rows}) %}
{%- endfor %}
{%- set machines = [
    ['^Ciągniki$', 'machine=tractors', 'all', 0], ['^Kombajny \\| zbożowe$', 'machine=combine_harvesters', 'all', 0],
    ['^Kombajny \\| buraczane$', 'machine=beet_harvesters', 'all', 0],
    ['^Kombajny \\| ziemnia-?czane$', 'machine=potato_harvesters', 'all', 0],
    ['^Siloso-?kombajny$', 'machine=forage_harvesters', 'all', 0],
    ['^Opryski-?wacze polowe$', 'machine=field_sprayers', 'all', 0],
    ['^Opryski-?wacze sado-?wnicze$', 'machine=orchard_sprayers', 'all', 0],
] %}
{%- set annex = 'raport_aneks' %}
{%- set grid = [
    {'table': 'aneks_01', 'entity': annex, 'title': '^Tabl\\. ?1\\. ', 'sheet': '^Tabl_1_', 'columns': years,
     'blocks': [['thousand_farms', '^W tysiącach$', '', ''], ['skip', '^W odsetkach$', '', '']],
     'rows': area_rows['aneks_01']},
    {'table': 'aneks_02', 'entity': annex, 'title': '^Tabl\\. ?2\\. ', 'sheet': '^Tabl_2_', 'year_rows': true,
     'blocks': [['thousand_farms', '^w tysiącach$', '', '']], 'rows': area_rows['aneks_02'], 'columns': [
        ['^Ogółem$', '', 'all', 0], ['\\| wyłącznie produkcję roślinną$', 'activity=crop_only', 'all', 0],
        ['\\| wyłącznie produkcję zwierzęcą$', 'activity=livestock_only', 'all', 0],
        ['\\| produkcję roślinną i zwierzęcą$', 'activity=crop_and_livestock', 'all', 0]]},
    {'table': 'aneks_09', 'entity': annex, 'title': '^Tabl\\. ?9\\. ', 'sheet': '^Tabl_9_', 'columns': years,
     'blocks': [['thousand_ha', '^W tysiącach hektarów$', 'Użytkowanie gruntów', 'Land use'],
                ['skip', '^W odsetkach$', '', '']],
     'rows': item_rows['aneks_09']},
    {'table': 'aneks_10', 'entity': annex, 'title': '^Tabl\\. ?10\\. ', 'sheet': '^Tabl_10_', 'year_rows': true,
     'label_col': 2, 'blocks': [['thousand_ha', '^w tysiącach hektarów$', '', '']], 'rows': area_rows['aneks_10'],
     'columns': [
        ['^Powierzchnia ogółem$', '', 'all', 0], ['^Użytki \\| razem$', 'land_use=agricultural_land', 'all', 0],
        ['w dobrej kulturze rolnej \\| razem$', 'land_use=agricultural_land_good_condition', 'all', 0],
        ['\\| zasiewy$', 'land_use=sown', 'all', 0], ['\\| grunty ugorowane$', 'land_use=fallow', 'all', 0],
        ['\\| uprawy trwałe$', 'land_use=permanent_crops', 'all', 0],
        ['\\| łąki trwałe$', 'land_use=permanent_meadows', 'all', 0],
        ['\\| pastwiska trwałe$', 'land_use=permanent_pastures', 'all', 0],
        ['^rolne \\| pozostałe$', 'land_use=agricultural_land_other', 'all', 0],
        ['^Lasy i grunty leśne$', 'land_use=forest', 'all', 0],
        ['^Pozostałe grunty$', 'land_use=other_land', 'all', 0]]},
    {'table': 'aneks_14', 'entity': annex, 'title': '^Tabl\\. ?14\\. ', 'sheet': '^Tabl_14_', 'columns': years,
     'blocks': [['thousand_ha', '^W tysiącach hektarów$', 'Powierzchnia zasiewów', 'Sown area'],
                ['skip', '^W odsetkach$', '', '']],
     'rows': item_rows['aneks_14']},
    {'table': 'aneks_15', 'entity': annex, 'title': '^Tabl\\. ?15\\. ', 'sheet': '^Tabl_15_', 'year_rows': true,
     'blocks': [['thousand_ha', '^w tysiącach hektarów$', '', '']], 'rows': area_rows['aneks_15'], 'columns': [
        ['^Powierzchnia zasiewów ogółem$', '', 'all', 0], ['\\| zboża \\| ogółem$', 'crop=cereals', 'all', 0],
        ['\\| zboża \\| w tym podsta-?wowe$', 'crop=cereals_basic', 'all', 0],
        ['\\| ziemniaki$', 'crop=potatoes', 'all', 0], ['\\| buraki cukrowe$', 'crop=sugar_beet', 'all', 0],
        ['\\| rzepak i rzepik$', 'crop=rapeseed', 'all', 0],
        ['\\| warzywa gruntowe$', 'crop=field_vegetables', 'all', 0]]},
    {'table': 'aneks_19', 'entity': annex, 'title': '^Tabl\\. ?19\\. ', 'sheet': '^Tabl_19_', 'columns': years,
     'blocks': [
        ['thousand_heads', '^W tysiącach sztuk$', 'Zwierzęta gospodarskie', 'Livestock', item_rows['aneks_19_heads']],
        ['thousand_lsu', '^W tysiącach sztuk dużych$', 'Zwierzęta gospodarskie',
         'Livestock', item_rows['aneks_19_lsu']]]},
    {'table': 'aneks_20', 'entity': annex, 'title': '^Tabl\\. ?20\\. ', 'sheet': '^Tabl_20_', 'year_rows': true,
     'blocks': [['thousand_heads', '^w tysiącach sztuk$', '', ''],
                ['heads_per_100_ha', '^W sztukach na 100 ha użytków rolnych$', '', '']],
     'rows': area_rows['aneks_20'], 'columns': [
        ['^Bydło \\| ogółem$', 'animal=cattle', 'all', 0], ['^Bydło \\| w tym krowy$', 'animal=cows', 'all', 0],
        ['^Świnie \\| ogółem$', 'animal=pigs', 'all', 0], ['^Świnie \\| w tym lochy$', 'animal=sows', 'all', 0],
        ['^Drób \\| ogółem$', 'animal=poultry', 'all', 0],
        ['^Drób \\| w tym kury nioski$', 'animal=laying_hens', 'all', 0]]},
    {'table': 'aneks_25', 'entity': annex, 'title': '^Tabl\\. ?25\\. ', 'sheet': '^Tabl_25_', 'columns': years,
     'rows': item_rows['aneks_25'], 'blocks': [
        ['thousand_tonnes', '^W tysiącach ton$', 'Zużycie nawozów (czysty składnik)',
         'Fertilisers used (pure component)'],
        ['kg_per_ha', '^W kg na 1 ha użytków rolnych$', 'Zużycie nawozów (czysty składnik) > na 1 ha użytków rolnych',
         'Fertilisers used (pure component) > per 1 ha of agricultural land'],
        ['kg_per_ha', '^W kg na 1 ha użytków rolnych w dobrej kulturze$',
         'Zużycie nawozów (czysty składnik) > na 1 ha użytków rolnych w dobrej kulturze',
         'Fertilisers used (pure component) > per 1 ha of agricultural land in good condition']]},
    {'table': 'aneks_28', 'entity': annex, 'title': '^Tabl\\. ?28\\. ', 'sheet': '^Tabl_28_', 'columns': years,
     'blocks': [['thousand_pieces', '^W tysiącach sztuk$', '', ''], ['skip', '^W odsetkach$', '', '']],
     'rows': item_rows['aneks_28']},
    {'table': 'aneks_29', 'entity': annex, 'title': '^Tabl\\. ?29\\. ', 'sheet': '^Tabl_29_', 'year_rows': true,
     'blocks': [['thousand_pieces', '^w tysiącach sztuk$', '', '']], 'rows': area_rows['aneks_29'],
     'columns': machines},
    {'table': 'aneks_33', 'entity': annex, 'title': '^Tabl\\. ?33\\. ?', 'sheet': '^Tabl_33_', 'year_rows': true,
     'blocks': [['thousand_households', '^w tysiącach$', '', '']], 'rows': area_rows['aneks_33'], 'columns': [
        ['\\| działalności rolniczej$', 'income_source=agricultural_activity', 'all', 0],
        ['\\| działalności pozarolniczej$', 'income_source=non_agricultural_activity', 'all', 0],
        ['\\| pracy najemnej$', 'income_source=hired_work', 'all', 0],
        ['\\| emerytury i renty$', 'income_source=pensions', 'all', 0],
        ['\\| niezarobkowych', 'income_source=other_unearned', 'all', 0]]},
    {'table': 'tabl_02', 'entity': 'charakterystyka_cz1', 'title': '^TABL\\. ?2\\. ', 'dash': 'missing',
     'columns': years, 'blocks': [
        ['', '^Liczba gospodarstw$', 'Liczba gospodarstw', 'Number of agricultural holdings', [
            ['Ogółem', 'Total', '(^| )Ogółem$', '', 'number'],
            ['Produkujących głównie na sprzedaż', 'Producing primarily for sale',
             '(^| )Produkujących głównie na sprzedaż$', '', 'number']]],
        ['', '^Powierzchnia użytków rolnych$', 'Powierzchnia użytków rolnych', 'Area of agricultural land', [
            ['Ogółem', 'Total', '(^| )Ogółem w ha$', '', 'ha'],
            ['W dobrej kulturze', 'In good condition', '(^| )W dobrej kulturze w ha$', '', 'ha']]],
        ['', '^Średnia wielkość gospodarstw$', 'Średnia wielkość gospodarstw',
         'Average size of agricultural holdings', [
            ['W hektarach użytków rolnych', 'In hectares of agricultural land', '(^| )W hektarach użytków rolnych$', '',
             'ha_per_holding'],
            ['W tys. euro SP', 'In thousand euro of standard output', '(^| )W tys\\. euro SP$', '', 'thousand_eur']]],
        ['', '^Pogłowie zwierząt gospodarskich$', 'Pogłowie zwierząt gospodarskich', 'Livestock', [
            ['W sztukach dużych', 'In livestock units', '(^| )W sztukach dużych$', '', 'lsu'],
            ['W sztukach dużych na 100 ha użytków rolnych', 'In livestock units per 100 ha of agricultural land',
             '(^| )W sztukach dużych na 100 ha użytków rolnych$', '', 'lsu_per_100_ha']]],
        ['', '^Liczba ciągników$', 'Liczba ciągników', 'Number of tractors', [
            ['Ogółem', 'Total', '(^| )Ogółem w szt\\.$', '', 'pieces'],
            ['Na 100 ha użytków rolnych', 'Per 100 ha of agricultural land',
             '(^| )Na 100 ha użytków rolnych w szt\\.$', '',
             'pieces_per_100_ha']]],
        ['', '^Zużycie NPK na 1 ha użytków rolnych w dobrej kulturze$',
         'Zużycie NPK na 1 ha użytków rolnych w dobrej kulturze',
         'Consumption of NPK fertilisers per 1 ha of agricultural land in good condition',
         [['', '', '(^| )W kg$', '', 'kg_per_ha']]],
        ['', '^Liczba pełnozatrudnionych$', 'Liczba pełnozatrudnionych', 'Number of full-time employees',
         [['', '', '(^| )W tysiącach AWU$', '', 'thousand_awu']]],
        ['', '^Liczba gospodarstw rolnych według klas wielkości ekonomicznej$',
         'Liczba gospodarstw rolnych według klas wielkości ekonomicznej',
         'Number of agricultural holdings by economic size class', [
            ['', '', '(^| )Ogółem$', '', 'number'],
            ['', '', '(^| )0 - 2 tys\\. euro$', 'economic_size=0_2', 'number'],
            ['', '', '(^| )2 - 4$', 'economic_size=2_4', 'number'],
            ['', '', '(^| )4 - 8$', 'economic_size=4_8', 'number'],
            ['', '', '(^| )8 - 15$', 'economic_size=8_15', 'number'],
            ['', '', '(^| )15-25$', 'economic_size=15_25', 'number'],
            ['', '', '(^| )25-50$', 'economic_size=25_50', 'number'],
            ['', '', '(^| )50-100$', 'economic_size=50_100', 'number'],
            ['', '', '(^| )100-500$', 'economic_size=100_500', 'number'],
            ['', '', '(^| )500-1000$', 'economic_size=500_1000', 'number'],
            ['', '', '(^| )1000 euro i więcej$', 'economic_size=ge_1000', 'number']]],
        ['', '^Liczba gospodarstw rolnych według typów rolniczych$',
         'Liczba gospodarstw rolnych według typów rolniczych',
         'Number of agricultural holdings by farm type', [
            ['', '', '(^| )Ogółem$', '', 'number'],
            ['', '', '(^| )Specjalizujące się w uprawach polowych$', 'farm_type=field_crops', 'number'],
            ['', '', '(^| )Specjalizujące się w uprawach ogrodniczych$', 'farm_type=horticulture', 'number'],
            ['', '', '(^| )Specjalizuj[aą]ce się w uprawach trwałych$', 'farm_type=permanent_crops', 'number'],
            ['', '', '(^| )Specjalizujące się w chowie zwierząt żywionych paszami objętościowymi$',
             'farm_type=grazing_livestock', 'number'],
            ['', '', '(^| )Specjalizujące się w chowie zwierząt żywionych paszami treściwymi$',
             'farm_type=granivores', 'number'],
            ['', '', '(^| )Mieszane-różne uprawy$', 'farm_type=mixed_crops', 'number'],
            ['', '', '(^| )Mieszane-różne zwierzęta$', 'farm_type=mixed_livestock', 'number'],
            ['', '', '(^| )Mieszane - różne uprawy i zwierzęta$', 'farm_type=mixed_crops_livestock', 'number'],
            ['', '', '(^| )Gospodarstwa niesklasyfikowane$', 'farm_type=non_classified', 'number']]]]},
    {'table': 'tabl_10', 'entity': 'charakterystyka_cz1', 'title': '^TABL\\. ?10\\. ', 'rows': area_rows['tabl_10'],
     'blocks': [['thousand_awu', '^w tysiącach AWU$', '', ''], ['skip', '^w odsetkach', '', '']], 'columns': [
        ['^Ogółem', '', 'all', 2020],
        ['^Gospodarstwa indywidualne .*\\| razem', '', 'private_farms', 2020],
        ['^Gospodarstwa indywidualne .*\\| rodzinna siła robocza', 'labour=family', 'private_farms', 2020],
        ['^Gospodarstwa indywidualne .*\\| pracownicy najemni stali', 'labour=permanent_employees',
         'private_farms', 2020],
        ['^Gospodarstwa indywidualne .*\\| pracownicy dorywczy', 'labour=temporary_workers', 'private_farms', 2020],
        ['^Gospodarstwa indywidualne .*\\| pracownicy kontraktowi', 'labour=contract_workers', 'private_farms', 2020],
        ['^Gospodarstwa indywidualne .*\\| pomoc sąsiedzka', 'labour=neighbourly_assistance', 'private_farms', 2020],
        ['^Gospodarstwa osób prawnych .*\\| razem', 'holding_group=legal_persons', 'all', 2020],
        ['^Gospodarstwa osób prawnych .*\\| pracownicy najemni stali',
         'holding_group=legal_persons,labour=permanent_employees', 'all', 2020],
        ['^Gospodarstwa osób prawnych .*\\| pracownicy dorywczy',
         'holding_group=legal_persons,labour=temporary_workers',
         'all', 2020],
        ['^Gospodarstwa osób prawnych .*\\| pracownicy kontraktowi',
         'holding_group=legal_persons,labour=contract_workers', 'all', 2020],
        ['^Gospodarstwa osób prawnych .*\\| pozostałe osoby', 'holding_group=legal_persons,labour=other',
         'all', 2020]]},
] %}
select * from ({{ gus_matrix_values(source('gus_psr2020', 'gus_psr2020_cells'), specs) }})
union all by name
select * from ({{ gus_grid_values(source('gus_psr2020', 'gus_psr2020_cells'), grid) }})
