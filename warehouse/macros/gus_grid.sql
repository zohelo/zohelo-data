{# GUS national tables read by an explicit row list (bronze.<source>_cells): short tables whose rows are a fixed list
   of items or groups and whose columns are years, holding groups or a breakdown, such as part 1 TABL. 2 and 10 of
   the PSR 2020 publication "Charakterystyka gospodarstw rolnych w 2020 r." and the national tables of the
   "Raport z wyników" annex (#2922). The matrix reader (gus_matrix.sql) needs an English column and headings; these
   tables have neither, or print units inside the labels, so every row read is named in the spec and found by its
   label as printed, never by row position. Output: the columns of gus_matrix_values (ambiguous is always false: a
   label that matches two rows of one block gives the same key twice and fails the Silver unique test).

   gus_grid_values(relation, specs, diagnose=false): one row per spec x row x column x period; with diagnose=true
   instead the value rows of the read blocks that no row of the spec names (the trial lists them; rows left out
   on purpose, such as shares, are in a block with unit 'skip'). A spec is a dict:
     table     short code of the table (kept in Silver)
     entity    the workbook (Bronze entity)
     title     regex (case-insensitive) on the sheet title (the text of rows 1-3)
     sheet     optional regex on the sheet name
     label_col optional column of the row labels (default 1; a table with a 'Lp.' column has 2)
     year_rows optional true: the period is the year of the nearest row above whose only non-empty cell is a year
               (19xx/20xx); otherwise the column's period
     dash      optional 'missing': '-' marks a value not collected (TABL. 2, 2010), not a magnitude zero
     blocks    [[unit, regex, path, path_en, rows], ...]: a block starts at a row with a cell whose label matches
               regex (case-sensitive, anchor it) and ends at the next block of the table; unit is the unit of its
               values ('skip': not read, such as the share blocks 'W odsetkach'; '': each row names its unit);
               path is put before the row's item path ('' none); rows optional, else the spec's rows
     rows      [[item_path, item_path_en, label regex, group, unit], ...]: the rows read; the label is the label
               column's text, spaces collapsed, dot leaders and footnote markers removed (gus_matrix_label), joined
               to the labels of the rows printed directly above it without a value and without an empty row
               between them (labels printed on two or three lines); group is the row's breakdown
               ('dimension=code', '' none); unit '' takes the block's
     columns   [[header regex, group, scope, period], ...]: the value columns, by their header path (the header
               rows' texts above the column, each carried to the right over its merged area, joined ' | '; the
               header starts at the row whose label column or a column left of it reads 'Wyszczególnienie',
               'Grupy obszarowe' or 'Lp.' and ends above the first block); group the column's breakdown
               ('dimension=code[,dimension=code]', '' none), scope 'all' or 'private_farms', period the year (0
               with year_rows)
   group_code = the row's and the column's breakdown joined with ',', '_T' when both are empty; two more columns than
   gus_matrix_values: row_group (the row's breakdown, null when none) and row_label (the label text its regex
   matched, the label of that breakdown).
   Values: as stored; GUS symbols as in gus_matrix_values ('-' magnitude zero: value 0, ok, unless dash = 'missing';
   a stored 0: below_half_unit; '.' missing, '#' confidential, 'x' not applicable: no value). #}

{% macro gus_grid_values(relation, specs, diagnose=false) %}
    with specs (table_code, entity, title_regex, sheet_regex, label_col, year_rows, dash_missing) as (
        values
        {%- for s in specs %}
        (
            '{{ s.table }}', '{{ s.entity }}', '{{ s.title }}',
            {{ "'" ~ s.sheet ~ "'" if s.sheet else 'cast(null as varchar)' }},
            {{ s.label_col or 1 }}, {{ 'true' if s.year_rows else 'false' }},
            {{ 'true' if s.dash == 'missing' else 'false' }}
        ){{ "," if not loop.last }}
        {%- endfor %}
    ),

    spec_blocks (table_code, block_no, unit_code, block_regex, block_path, block_path_en) as (
        values
        {%- for s in specs %}{% set outer = loop %}{% for b in s.blocks %}
        ('{{ s.table }}', {{ loop.index }}, '{{ b[0] }}', '{{ b[1] }}', '{{ b[2] }}', '{{ b[3] }}')
        {{- "," if not (outer.last and loop.last) }}
        {%- endfor %}{% endfor %}
    ),

    spec_rows (table_code, block_no, item_path, item_path_en, label_regex, row_group, row_unit) as (
        values
        {%- set ns = namespace(first=true) %}
        {%- for s in specs %}{% for b in s.blocks %}{% set block_no = loop.index %}
        {%- if b[0] != 'skip' %}{% for r in (b[4] if b | length > 4 else s.rows) %}
        {{- "," if not ns.first }}{% set ns.first = false %}
        ('{{ s.table }}', {{ block_no }}, '{{ r[0] }}', '{{ r[1] }}', '{{ r[2] }}', '{{ r[3] }}', '{{ r[4] }}')
        {%- endfor %}{% endif %}{% endfor %}{% endfor %}
    ),

    spec_columns (table_code, header_regex, col_group, scope_code, period_year) as (
        values
        {%- for s in specs %}{% set outer = loop %}{% for c in s.columns %}
        ('{{ s.table }}', '{{ c[0] }}', '{{ c[1] }}', '{{ c[2] }}', {{ c[3] }})
        {{- "," if not (outer.last and loop.last) }}
        {%- endfor %}{% endfor %}
    ),

    cells as (
        select
            entity,
            member,
            sheet_name,
            row_number,
            column_number,
            value_text,
            source_version,
            raw_sha256,
            trim(regexp_replace(
                replace(replace(replace(replace(value_text, chr(160), ' '), chr(8203), ''), '–', '-'), '—', '-'),
                '\s+', ' ', 'g'
            )) as txt
        from ({{ xlsx_newest_cells(relation) }})
    ),

    flagged as (
        select
            *,
            regexp_matches(txt, '^-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?$') as is_number,
            txt in ('-', '.', '#', 'x', 'X') as is_symbol,
            {{ gus_matrix_label('txt') }} as label
        from cells
    ),

    titles as (
        select entity, member, sheet_name, string_agg(txt, ' ' order by row_number, column_number) as title
        from flagged
        where row_number <= 3
        group by all
    ),

    matched as (
        select t.entity, t.member, t.sheet_name, s.*
        from titles as t
        inner join specs as s
            on t.entity = s.entity
            and regexp_matches(t.title, '(?i)' || s.title_regex)
            and (s.sheet_regex is null or regexp_matches(t.sheet_name, s.sheet_regex))
    ),

    sheet_cells as (
        select c.*, m.table_code, m.label_col, m.year_rows, m.dash_missing
        from flagged as c
        inner join matched as m using (entity, member, sheet_name)
    ),

    header_start as (
        select entity, member, sheet_name, min(row_number) as first_header_row
        from sheet_cells
        where column_number <= label_col and regexp_matches(label, '^(?i)(wyszczególnienie|grupy obszarowe|lp\.?$)')
        group by all
    ),

    block_rows as (
        select distinct
            c.entity, c.member, c.sheet_name, c.row_number, b.block_no, b.unit_code, b.block_path, b.block_path_en
        from sheet_cells as c
        inner join header_start as h using (entity, member, sheet_name)
        inner join spec_blocks as b on c.table_code = b.table_code and regexp_matches(c.label, b.block_regex)
        where c.row_number > h.first_header_row
    ),

    first_block as (
        select entity, member, sheet_name, min(row_number) as first_block_row
        from block_rows
        group by all
    ),

    header_cells as (
        select c.entity, c.member, c.sheet_name, c.row_number, c.column_number, c.txt
        from sheet_cells as c
        inner join header_start as h using (entity, member, sheet_name)
        inner join first_block as f using (entity, member, sheet_name)
        where
            c.row_number between h.first_header_row and f.first_block_row - 1
            and c.column_number > c.label_col and c.txt <> ''
    ),

    header_rows as (
        select distinct entity, member, sheet_name, row_number from header_cells
    ),

    value_columns as (
        select distinct entity, member, sheet_name, column_number
        from sheet_cells
        where column_number > label_col
    ),

    header_spans as (
        select v.entity, v.member, v.sheet_name, v.column_number, h.row_number, hc.column_number as start_col, hc.txt
        from value_columns as v
        inner join header_rows as h using (entity, member, sheet_name)
        asof join header_cells as hc
            on v.entity = hc.entity and v.member = hc.member and v.sheet_name = hc.sheet_name
            and h.row_number = hc.row_number and v.column_number >= hc.column_number
    ),

    header_paths as (
        -- a header cell covers the columns to its right until a header cell in its own or a higher row starts
        select
            s.entity, s.member, s.sheet_name, s.column_number,
            string_agg(s.txt, ' | ' order by s.row_number) as header_path
        from header_spans as s
        where not exists (
            select 1 from header_cells as up
            where up.entity = s.entity and up.member = s.member and up.sheet_name = s.sheet_name
                and up.row_number < s.row_number and up.column_number > s.start_col
                and up.column_number <= s.column_number
        )
        group by all
    ),

    read_columns as (
        select
            hp.entity, hp.member, hp.sheet_name, hp.column_number, hp.header_path, sc.col_group, sc.scope_code,
            sc.period_year
        from header_paths as hp
        inner join matched as m using (entity, member, sheet_name)
        inner join spec_columns as sc
            on m.table_code = sc.table_code and regexp_matches(hp.header_path, '(?i)' || sc.header_regex)
    ),

    value_rows as (
        select distinct c.entity, c.member, c.sheet_name, c.row_number
        from sheet_cells as c
        inner join read_columns as rc using (entity, member, sheet_name, column_number)
        where c.is_number or c.is_symbol
    ),

    lines as (
        select
            c.entity, c.member, c.sheet_name, c.row_number, c.label,
            v.row_number is not null as has_value,
            -- rows printed without an empty row between them share run_id
            c.row_number - row_number() over w as run_id
        from sheet_cells as c
        inner join first_block as f using (entity, member, sheet_name)
        left join value_rows as v using (entity, member, sheet_name, row_number)
        where c.column_number = c.label_col and c.label is not null and c.row_number >= f.first_block_row
        window w as (partition by c.entity, c.member, c.sheet_name order by c.row_number)
    ),

    counted as (
        select
            *,
            count(*) filter (where has_value) over (
                partition by entity, member, sheet_name order by row_number
                rows between unbounded preceding and 1 preceding
            ) as values_above
        from lines
    ),

    data_rows as (
        -- the label joined to the labels printed directly above it without a value (one label on several lines)
        select
            v.entity, v.member, v.sheet_name, v.row_number,
            trim(coalesce((
                select string_agg(p.label, ' ' order by p.row_number)
                from counted as p
                where p.entity = v.entity and p.member = v.member and p.sheet_name = v.sheet_name
                    and p.run_id = v.run_id and p.values_above = v.values_above and p.row_number < v.row_number
                    and not p.has_value
            ) || ' ', '') || v.label) as full_label
        from counted as v
        where v.has_value
    ),

    year_marks as (
        select entity, member, sheet_name, row_number, cast(max(txt) as integer) as row_year
        from sheet_cells
        where txt <> ''
        group by all
        having count(*) = 1 and regexp_matches(max(txt), '^(19|20)[0-9]{2}$')
    ),

    blocked as (
        select d.*, b.block_no, b.unit_code, b.block_path, b.block_path_en, y.row_year
        from data_rows as d
        asof inner join block_rows as b
            on d.entity = b.entity and d.member = b.member and d.sheet_name = b.sheet_name
            and d.row_number > b.row_number
        asof left join year_marks as y
            on d.entity = y.entity and d.member = y.member and d.sheet_name = y.sheet_name
            and d.row_number > y.row_number
    ),

    named as (
        select
            b.*, m.table_code, m.year_rows, m.dash_missing,
            r.label_regex, r.item_path, r.item_path_en, r.row_group, r.row_unit
        from blocked as b
        inner join matched as m using (entity, member, sheet_name)
        left join spec_rows as r
            on m.table_code = r.table_code and b.block_no = r.block_no and regexp_matches(b.full_label, r.label_regex)
        where b.unit_code <> 'skip'
    ){% if diagnose %}

    select table_code, sheet_name, row_number, block_no, full_label
    from named
    where label_regex is null
    {%- else %},

    picked as (
        select
            n.table_code,
            rc.scope_code,
            coalesce(nullif(n.row_unit, ''), n.unit_code) as unit_code,
            concat_ws(' > ', nullif(n.block_path, ''), nullif(n.item_path, '')) as item_path,
            concat_ws(' > ', nullif(n.block_path_en, ''), nullif(n.item_path_en, '')) as item_path_en,
            coalesce(nullif(concat_ws(',', nullif(n.row_group, ''), nullif(rc.col_group, '')), ''), '_T') as group_code,
            case when n.year_rows then n.row_year else rc.period_year end as period_year,
            nullif(n.row_group, '') as row_group,
            case when n.row_group <> '' then trim(regexp_extract(n.full_label, n.label_regex)) end as row_label,
            n.dash_missing, n.entity, n.member, n.sheet_name, n.row_number, rc.column_number, rc.header_path
        from named as n
        inner join read_columns as rc using (entity, member, sheet_name)
        where n.label_regex is not null
    )

    select
        p.table_code,
        p.scope_code,
        p.unit_code,
        p.item_path,
        p.item_path_en,
        p.group_code,
        p.period_year,
        p.entity,
        p.member,
        p.sheet_name,
        p.row_number,
        p.column_number,
        p.header_path,
        p.row_group,
        p.row_label,
        c.value_text,
        case
            when c.is_number then cast(c.txt as double)
            when c.txt = '-' and not p.dash_missing then 0.0
        end as value,
        case
            when c.is_number and cast(c.txt as double) = 0 then 'below_half_unit'
            when c.is_number or (c.txt = '-' and not p.dash_missing) then 'ok'
            when c.txt in ('-', '.') then 'missing'
            when c.txt = '#' then 'confidential'
            when lower(c.txt) = 'x' then 'not_applicable'
            else 'unparsed'
        end as cell_status,
        false as ambiguous,
        c.source_version,
        c.raw_sha256
    from picked as p
    inner join sheet_cells as c
        on p.entity = c.entity and p.member = c.member and p.sheet_name = c.sheet_name
        and p.row_number = c.row_number and p.column_number = c.column_number
    {%- endif %}
{% endmacro %}
