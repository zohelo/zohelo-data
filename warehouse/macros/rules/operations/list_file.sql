{#- OPER-036. The list a model names in its settings, `config(list_file='dimension_lists/activity.csv')`, the path from the
    folder warehouse/.

    list_file() takes no argument, reads that setting of the model it stands in, and gives a FROM item:
        select code, name_pl from {{ list_file() }}
    All columns are text ("01" stays "01"), an empty cell is null. A file that does not exist ends the build of the model
    with "no file activty.csv". -#}
{% macro list_file() -%}
    {%- set file_path = config.get('list_file')
        or (model['config'].get('list_file')
            if model and model['config'] is defined else none) -%}
    {%- if not file_path -%}
        {{ exceptions.raise_compiler_error("no list_file configured") }}
    {%- endif -%}
    {%- if not modules.os.path.exists(file_path) -%}
        {{ exceptions.raise_compiler_error(
            "no file " ~ modules.os.path.basename(file_path)
        ) }}
    {%- endif -%}
    read_csv_auto('{{ file_path }}', all_varchar=True)
{%- endmacro %}
