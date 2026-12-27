{#- CLEAN-002. The rule before_replace__left_out for tables of silver (relation.schema is silver). The words, the
    description and the default limit are those of warehouse/clean_rules/left_out.py; the macro reads the description
    of the model in `model.config.meta.left_out`. `input` is a table of the store: relation.database ~ '.' ~ input.
    What is allowed is printed in the output of the run (log with info=true) as "silver.x: left out 0.6 percent: ...";
    more than the limit is the reason with which the table is stopped. -#}
{% macro before_replace__left_out(relation, copy) %}
    {% set schema_ok = false %}
    {% if relation is defined and relation is not none and relation.schema is defined %}
        {% if relation.schema == 'silver' or relation.schema.endswith('silver') %}
            {% set schema_ok = true %}
        {% endif %}
    {% endif %}

    {% if schema_ok %}
        {% set left_out = none %}
        {% if model is defined and model is not none %}
            {% if model.config is defined and model.config.meta is defined %}
                {% set left_out = model.config.meta.get('left_out') if model.config.meta.get is defined else model.config.meta.left_out %}
            {% elif model.meta is defined %}
                {% set left_out = model.meta.get('left_out') if model.meta.get is defined else model.meta.left_out %}
            {% elif model.get is defined %}
                {% set left_out = model.get('config', {}).get('meta', {}).get('left_out') %}
                {% if left_out is none %}
                    {% set left_out = model.get('meta', {}).get('left_out') %}
                {% endif %}
            {% endif %}
        {% endif %}

        {% if left_out is not none and left_out is mapping %}
            {% set input_src = left_out.get('input') %}
            {% set reasons = left_out.get('reasons') %}
            {% set limit = left_out.get('left_out_limit', 1) | float %}
            {% set has_limit = 'left_out_limit' in left_out %}
            {% set has_reason = 'reason' in left_out %}
            {% set custom_reason = left_out.get('reason') %}

            {% if has_limit and not has_reason %}
                {{ exceptions.raise_compiler_error("silver." ~ relation.identifier ~ ": left_out_limit without a reason") }}
            {% endif %}

            {% if input_src is not none and reasons is not none %}
                {% set full_input = relation.database ~ '.' ~ input_src if '.' not in input_src else input_src %}

                {% set total_query = "SELECT count(*) FROM " ~ full_input %}
                {% set total_res = run_query(total_query) %}
                {% set total_rows = total_res.rows[0][0] if total_res and total_res.rows and total_res.rows[0] else 0 %}

                {% if total_rows > 0 and reasons %}
                    {% set case_clauses = [] %}
                    {% for r_name, r_cond in reasons.items() %}
                        {% set escaped_name = r_name | replace("'", "''") %}
                        {% do case_clauses.append("WHEN " ~ r_cond ~ " THEN '" ~ escaped_name ~ "'") %}
                    {% endfor %}

                    {% set eval_query %}
                        WITH evaluated AS (
                            SELECT
                                CASE
                                    {{ case_clauses | join("\n") }}
                                    ELSE NULL
                                END AS matched_reason
                            FROM {{ full_input }}
                        )
                        SELECT matched_reason, count(*) as cnt
                        FROM evaluated
                        WHERE matched_reason IS NOT NULL
                        GROUP BY matched_reason
                    {% endset %}

                    {% set counts_res = run_query(eval_query) %}
                    {% set reason_counts = {} %}
                    {% if counts_res and counts_res.rows %}
                        {% for row in counts_res %}
                            {% do reason_counts.update({row[0]: row[1]}) %}
                        {% endfor %}
                    {% endif %}

                    {% set active_reasons = [] %}
                    {% set total_left = namespace(val=0) %}
                    {% for r_name in reasons.keys() %}
                        {% set cnt = reason_counts.get(r_name, 0) %}
                        {% if cnt > 0 %}
                            {% do active_reasons.append(r_name ~ " " ~ cnt) %}
                            {% set total_left.val = total_left.val + cnt %}
                        {% endif %}
                    {% endfor %}

                    {% if total_left.val > 0 %}
                        {% set share = (total_left.val | float / total_rows) * 100 %}
                        {% set share_str = ("%.2f" % share).rstrip("0").rstrip(".") %}
                        {% set reasons_text = active_reasons | join(", ") %}

                        {% if share > limit %}
                            {% if has_reason and custom_reason %}
                                {% set err_msg = "silver." ~ relation.identifier ~ ": left out " ~ share_str ~ " percent, the limit is " ~ limit ~ ": " ~ reasons_text ~ " (" ~ custom_reason ~ ")" %}
                            {% else %}
                                {% set err_msg = "silver." ~ relation.identifier ~ ": left out " ~ share_str ~ " percent, the limit is " ~ limit ~ ": " ~ reasons_text %}
                            {% endif %}
                            {{ exceptions.raise_compiler_error(err_msg) }}
                        {% else %}
                            {% if has_reason and custom_reason %}
                                {% set success_msg = "silver." ~ relation.identifier ~ ": left out " ~ share_str ~ " percent: " ~ reasons_text ~ " (the limit is " ~ limit ~ ": " ~ custom_reason ~ ")" %}
                            {% else %}
                                {% set success_msg = "silver." ~ relation.identifier ~ ": left out " ~ share_str ~ " percent: " ~ reasons_text %}
                            {% endif %}
                            {{ log(success_msg, info=True) }}
                        {% endif %}
                    {% endif %}
                {% endif %}
            {% endif %}
        {% endif %}
    {% endif %}
{% endmacro %}
