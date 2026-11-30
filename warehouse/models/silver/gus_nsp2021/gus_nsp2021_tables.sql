{# GUS Narodowy Spis Powszechny Ludności i Mieszkań 2021 (register PLS-005): curated final-results tables, Poland and
   the 16 voivodeships, from the newest copy of each declared workbook (bronze.gus_nsp2021_cells).
   Grain: table_code x measure_code x area_name x group_code x period_year (census reference date 31 March 2021; the
   2011 census values printed beside them have period_year 2011).
   Tables are found by title and column header (macro gus_table_values, warehouse/macros/gus_tables.sql):
   - population: TABL. 2 "Ludność według województw - dynamika zmian": Ogółem | 2011 and | 2021 (population),
     Miasta | 2021 (population_urban), Wieś | 2021 (population_rural), Ludność miejska w % | 2021 (urban_share)
   - labour: TABL. 1 "Aktywność ekonomiczna ludności w wieku 15 lat lub więcej" by voivodeship (sheet "TABL. 1.";
     tables 1, 2, 5 and 6 of the workbook share the title), block Ogółem: activity rate, employment rate and
     unemployment rate in % (census definitions, persons aged 15+)
   - dwellings: TABL. 1 "Mieszkania zamieszkane i ludność w mieszkaniach według województw" of the housing workbook
     (warunki_mieszkaniowe): inhabited dwellings, rooms, useful floor area in m2, population in dwellings
   - housing: TABL. 2 "Podstawowe wskaźniki warunków mieszkaniowych według województw": average rooms per dwelling,
     persons per dwelling, persons per room, useful floor area in m2 per dwelling and per person
   Both housing tables print each area as "<AREA> | 2011 | values" followed by an unlabelled " | 2021 | values" row
   (spec option carry), Poland as "OGÓŁEM TOTAL" under the heading "POLSKA POLAND" (second macro call with its own
   Poland label, so the population and labour tables keep the default); 2011 in the administrative division of
   1 January 2011, 2021 of 31 March 2021 (the table notes; voivodeships unchanged). Left out: the urban and rural rows
   under each area, the "2011=100" index rows of TABL. 1, tables 3 to 16 and the building tables.
   Values as published. #}
{% set specs = [
    {'table': 'population', 'title': 'LUDNOŚĆ WEDŁUG WOJEWÓDZTW - DYNAMIKA ZMIAN', 'measure': 'population',
     'header': '(^|\\| )Ogółem Total \\| 2021$', 'unit': 'persons', 'period': 2021},
    {'table': 'population', 'title': 'LUDNOŚĆ WEDŁUG WOJEWÓDZTW - DYNAMIKA ZMIAN', 'measure': 'population',
     'header': '(^|\\| )Ogółem Total \\| 2011$', 'unit': 'persons', 'period': 2011},
    {'table': 'population', 'title': 'LUDNOŚĆ WEDŁUG WOJEWÓDZTW - DYNAMIKA ZMIAN', 'measure': 'population_urban',
     'header': '(^|\\| )Miasta Urban areas \\| 2021$', 'unit': 'persons', 'period': 2021},
    {'table': 'population', 'title': 'LUDNOŚĆ WEDŁUG WOJEWÓDZTW - DYNAMIKA ZMIAN', 'measure': 'population_rural',
     'header': '(^|\\| )Wieś Rural areas \\| 2021$', 'unit': 'persons', 'period': 2021},
    {'table': 'population', 'title': 'LUDNOŚĆ WEDŁUG WOJEWÓDZTW - DYNAMIKA ZMIAN', 'measure': 'urban_share',
     'header': '(^|\\| )Ludność miejska w % .*\\| 2021$', 'unit': 'pct_population', 'period': 2021},
    {'table': 'labour', 'title': 'AKTYWNOŚĆ EKONOMICZNA LUDNOŚCI W WIEKU 15 LAT', 'measure': 'activity_rate',
     'header': '(^|\\| )Współ-?czynnik aktywności', 'unit': 'pct', 'period': 2021, 'block': '^Ogółem',
     'sheet': '^TABL\\. 1\\.$'},
    {'table': 'labour', 'title': 'AKTYWNOŚĆ EKONOMICZNA LUDNOŚCI W WIEKU 15 LAT', 'measure': 'employment_rate',
     'header': '(^|\\| )Wskaźnik zatrudnienia', 'unit': 'pct', 'period': 2021, 'block': '^Ogółem',
     'sheet': '^TABL\\. 1\\.$'},
    {'table': 'labour', 'title': 'AKTYWNOŚĆ EKONOMICZNA LUDNOŚCI W WIEKU 15 LAT', 'measure': 'unemployment_rate',
     'header': '(^|\\| )Stopa bezrobocia', 'unit': 'pct', 'period': 2021, 'block': '^Ogółem',
     'sheet': '^TABL\\. 1\\.$'},
] %}
{% set housing = [] %}
{% for period in [2011, 2021] %}
    {% for m in [
        ['dwellings', 'MIESZKANIA ZAMIESZKANE I LUDNOŚĆ W MIESZKANIACH WEDŁUG WOJEWÓDZTW', 'dwellings',
         '(^|\\| )Mieszkania Dwellings', 'dwellings'],
        ['dwellings', 'MIESZKANIA ZAMIESZKANE I LUDNOŚĆ W MIESZKANIACH WEDŁUG WOJEWÓDZTW', 'rooms',
         '(^|\\| )Izby Rooms', 'rooms'],
        ['dwellings', 'MIESZKANIA ZAMIESZKANE I LUDNOŚĆ W MIESZKANIACH WEDŁUG WOJEWÓDZTW', 'floor_area',
         '(^|\\| )Powierzchnia użytkowa mieszkań w m2', 'm2'],
        ['dwellings', 'MIESZKANIA ZAMIESZKANE I LUDNOŚĆ W MIESZKANIACH WEDŁUG WOJEWÓDZTW', 'population_in_dwellings',
         '(^|\\| )Ludność w mieszkaniach', 'persons'],
        ['housing', 'PODSTAWOWE WSKAŹNIKI WARUNKÓW MIESZKANIOWYCH WEDŁUG WOJEWÓDZTW', 'rooms_per_dwelling',
         '(^|\\| )Przeciętna liczba .*\\| izb w 1 mieszkaniu', 'rooms_per_dwelling'],
        ['housing', 'PODSTAWOWE WSKAŹNIKI WARUNKÓW MIESZKANIOWYCH WEDŁUG WOJEWÓDZTW', 'persons_per_dwelling',
         '(^|\\| )Przeciętna liczba .*\\| osób w 1 mieszkaniu', 'persons_per_dwelling'],
        ['housing', 'PODSTAWOWE WSKAŹNIKI WARUNKÓW MIESZKANIOWYCH WEDŁUG WOJEWÓDZTW', 'persons_per_room',
         '(^|\\| )Przeciętna liczba .*\\| osób na 1 izbę', 'persons_per_room'],
        ['housing', 'PODSTAWOWE WSKAŹNIKI WARUNKÓW MIESZKANIOWYCH WEDŁUG WOJEWÓDZTW', 'floor_area_per_dwelling',
         '(^|\\| )Przeciętna powierzchnia użytkowa w m2 .*\\| 1 mieszkania 1 dwelling', 'm2_per_dwelling'],
        ['housing', 'PODSTAWOWE WSKAŹNIKI WARUNKÓW MIESZKANIOWYCH WEDŁUG WOJEWÓDZTW', 'floor_area_per_person',
         '(^|\\| )Przeciętna powierzchnia użytkowa w m2 .*\\| na 1 osobę per 1 person', 'm2_per_person'],
    ] %}
        {% do housing.append({'table': m[0], 'title': m[1], 'measure': m[2], 'header': m[3], 'unit': m[4],
                              'period': period, 'carry': true}) %}
    {% endfor %}
{% endfor %}
select * from ({{ gus_table_values(source('gus_nsp2021', 'gus_nsp2021_cells'), specs) }})
union all
select * from ({{ gus_table_values(source('gus_nsp2021', 'gus_nsp2021_cells'), housing, '^(polska|poland|ogółem)') }})
