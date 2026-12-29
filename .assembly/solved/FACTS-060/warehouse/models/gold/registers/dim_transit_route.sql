{# The routes of all cities in one list: one settings line per city (its source, whose Silver routes are
   ref('<source>_routes'), and its TERC code). Each city's routes come from poc_gtfs_route_entities, joined with union all. #}
{% set cities = [
    {'source': 'gtfs_gdansk', 'terc': '2261011'},
    {'source': 'gtfs_krakow', 'terc': '1261011'},
    {'source': 'gtfs_poznan', 'terc': '3064011'},
    {'source': 'gtfs_wroclaw', 'terc': '0264011'},
] %}

with routes as (
    {% for city in cities %}
        {{ poc_gtfs_route_entities(city.source, ref(city.source ~ '_routes'), city.terc) }}
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
)

select
    {{ poc_sk('transit_route', ['route_key']) }} as transit_route_sk,
    r.*
from routes as r
