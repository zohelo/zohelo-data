{#- OPER-036. The list a model names in its settings, `config(list_file='dimension_lists/activity.csv')`, the path from the
    folder warehouse/.

    list_file() takes no argument, reads that setting of the model it stands in, and gives a FROM item:
        select code, name_pl from {{ list_file() }}
    All columns are text ("01" stays "01"), an empty cell is null. A file that does not exist ends the build of the model
    with "no file activty.csv". -#}
{% macro list_file() %}
  {#- Only a build knows the path; a reader of the text alone, such as sqlfluff, sees a function call all the same. -#}
  {%- set path = 'list' -%}
  {%- if execute -%}
    {%- set name = config.require('list_file') -%}
    {%- set path = invocation_args_dict['project_dir'] ~ '/' ~ name -%}
    {%- if run_query("select file from glob('" ~ path ~ "')").rows | length == 0 -%}
      {{ exceptions.raise_compiler_error('no file ' ~ name.split('/')[-1]) }}
    {%- endif -%}
  {%- endif -%}
  read_csv('{{ path }}', header = true, all_varchar = true)
{% endmacro %}
