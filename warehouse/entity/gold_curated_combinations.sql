-- Curated feed (gold.facts, warehouse/facts.py; Gold redesign P4 PR 5, #3665 choices 3, 4 and 7): the key of the
-- source combination dimension of every dataset and breakdown text of ONE curated block (`build`: a registered dbt
-- build stage gold_stage.build_*, the common observation shape), read by gold_observations.sql as `combinations`.
-- The same formula as dbt's gold.dim_breakdown and gold.dim_series (poc_breakdown_sk(), macros/poc_keys.sql):
-- poc_sk('breakdown', [source_system, dataset_key, canonical]), canonical = the text's (dimension id, code) pairs
-- sorted, written `dim=code`, joined by `;`, with `\`, `;` and `=` escaped by a backslash ('' for no pairs). The
-- dataset is poc_breakdown_dataset_key() (macros/source_registration.sql): warehouse/facts.py puts the registrations'
-- expression in place of the marked default, as it does in gold_observations.sql. A curated block holds many
-- block_id values, so unlike gold_breakdown_combinations.sql nothing here assumes one block per file.
select
    dataset_key,
    breakdown_json,
    cast(
        cast(
            cast(
                '0x'
                || substr(
                    md5(
                        'breakdown|' || source_system || '|' || dataset_key || '|'
                        || coalesce(
                            array_to_string(
                                list_transform(
                                    list_sort(
                                        coalesce(
                                            list_transform(
                                                map_entries(json_transform(breakdown_json, '"MAP(VARCHAR, VARCHAR)"')),
                                                lambda e: {'d': e['key'], 'c': e['value']}
                                            ),
                                            []
                                        )
                                    ),
                                    lambda x: replace(replace(replace(x['d'], '\', '\\'), ';', '\;'), '=', '\=')
                                    || '='
                                    || replace(replace(replace(x['c'], '\', '\\'), ';', '\;'), '=', '\=')
                                ),
                                ';'
                            ),
                            ''
                        )
                    ),
                    1,
                    16
                ) as ubigint
            ) as bit
        ) as bigint
    ) as breakdown_sk
from (
    select distinct
        source_system,
        (/* breakdown_dataset */ source_system || ':' || block_id) as dataset_key,
        breakdown_json
    from build
)
