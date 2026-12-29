{# The stops of all cities in one list: one settings line per city (its source, whose Silver stops are
   ref('<source>_stops'), and its TERC code). Each city's stops come from poc_gtfs_stop_entities, joined with union all. #}
{% set cities = [
    {'source': 'gtfs_gdansk', 'terc': '2261011'},
    {'source': 'gtfs_krakow', 'terc': '1261011'},
    {'source': 'gtfs_poznan', 'terc': '3064011'},
    {'source': 'gtfs_wroclaw', 'terc': '0264011'},
] %}

with stops as (
    {% for city in cities %}
        {{ poc_gtfs_stop_entities(city.source, ref(city.source ~ '_stops'), city.terc) }}
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
)

select
    {{ poc_sk('transit_stop', ['stop_key']) }} as transit_stop_sk,
    s.*
from stops as s
