{# A value converted by pure scale (D33). For a power-of-ten ratio (every unit.csv factor today) the decimal point
   of the published value's shortest decimal text is moved by the ratio's exponent and the text is read back, so
   the result is the double nearest to the exact decimal (1035491784197.4406 US$ → 1035491.7841974406 million US$,
   12.3 thousand → 12300) with the published decimals shifted by the factor and no float artefacts; any other ratio
   multiplies. NaN and infinite values are returned as they are. #}
{% macro poc_rescale(value, ratio) %}
    case
        when not isfinite(cast({{ value }} as double)) then cast({{ value }} as double)
        when abs(log10({{ ratio }}) - round(log10({{ ratio }}))) < 1e-9 then cast(
            regexp_extract(cast(cast({{ value }} as double) as varchar), '^[^eE]*')
            || 'e'
            || cast(
                coalesce(try_cast(regexp_extract(cast(cast({{ value }} as double) as varchar), '[eE]([-+]?[0-9]+)', 1) as integer), 0)
                + cast(round(log10({{ ratio }})) as integer)
                as varchar
            )
            as double
        )
        else cast({{ value }} as double) * {{ ratio }}
    end
{% endmacro %}
