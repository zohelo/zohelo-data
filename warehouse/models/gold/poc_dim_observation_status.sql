{{ config(alias='dim_observation_status') }}
{# Gold PoC: observation status flags, conformed over SDMX OBS_STATUS (Eurostat) and the GUS flags.
   observation_status_sk is the surrogate key of the Gold redesign (poc_sk, macros/poc_keys.sql); no special or
   inferred members (#3633 item 6). #}
select
    t.observation_status_key,
    t.name_en,
    t.name_pl,
    t.suppressed,
    {{ poc_sk('observation_status', ['t.observation_status_key']) }} as observation_status_sk,
    false as is_special,
    false as is_inferred
from (
    values
    ('ok', 'Normal value', 'wartość normalna', false),
    ('provisional', 'Provisional', 'dane wstępne', false),
    ('estimated', 'Estimated', 'szacunek', false),
    ('forecast', 'Forecast', 'prognoza', false),
    ('confidential', 'Confidential', 'dane poufne', true),
    ('break', 'Break in time series', 'przerwa w szeregu', false),
    ('low_reliability', 'Low reliability', 'niska wiarygodność', false),
    ('definition_differs', 'Definition differs', 'odmienna definicja', false),
    ('not_significant', 'Not significant', 'nieistotne', false),
    ('flagged', 'Flagged by the source', 'oznaczone przez źródło', false),
    ('conflicting_values', 'Several published values, one kept', 'kilka opublikowanych wartości', false)
) as t (observation_status_key, name_en, name_pl, suppressed)
