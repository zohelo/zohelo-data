{#- The table gold.dim_spending_purpose, agreed. One row per code of a version of the list warehouse/dimension_lists/spending_purpose.csv, and the special members. The list is
    finished: code, version, parent_code, level, name_pl, name_en, valid_from, valid_to. The model reads it as
        {{ config(alias='dim_spending_purpose', list_file='dimension_lists/spending_purpose.csv') }}  ...  from {{ list_file() }}
    (list_file: .assembly/agreed/warehouse/macros/rules/operations/list_file.sql; all columns come as text).

    Columns of the table, in this order:
        spending_purpose_sk       bigint, poc_sk('spending_purpose', [spending_purpose_key]) (warehouse/macros/poc_keys.sql)
        spending_purpose_key      text, "<version>:<code>"; a special member has its sign alone
        code, version   text, as in the file; both null for a special member
        parent_key      text, "<version>:<parent_code>"; null for a code at the top
        level           integer; -1 for a special member
        name_pl, name_en
        valid_from, valid_to    date
        is_special      boolean
        is_inferred     boolean, always false
    Special members: _T "Razem" / "Total", _Z "Nie dotyczy" / "Not applicable", _U "Nieznane" / "Unknown",
    _X "Niedopasowane" / "Not matched". A code of a publisher that is not in the list belongs to _X.

    A code whose upper code is not in the same version of the list stops the build of the table before anything is replaced:
    the query itself ends with error('no upper code: <version>:<code>'), all such codes sorted and joined by ", ".

    The description file _dim_spending_purpose.yml has `config: {meta: {table_type: conformed_dimension, rows_at_most: <n>}}`, n at
    least the number of rows and at most ten times it, a description of the model and of every column, and the tests
    not_null and unique on spending_purpose_sk and spending_purpose_key. -#}
