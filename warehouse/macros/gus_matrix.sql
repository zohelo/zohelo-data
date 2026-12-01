{# GUS characteristics matrices (bronze.<source>_cells): tables whose rows are characteristics (measures) and whose
   columns are a breakdown, such as part 1 of the PSR 2020 publication "Charakterystyka gospodarstw rolnych w 2020 r."
   (TABL. 3 to 9, 11 and 12: hundreds of rows of characteristics of the holdings by area group, type of activity,
   economic size, farm type, sex and age of the manager). The reader of warehouse/macros/gus_tables.sql takes rows as
   areas or groups; this one takes rows as items, identified by their labels, never by row position.

   gus_matrix_values(relation, specs): one row per spec x item x column x period. A spec is a dict:
     table    short code of the table (kept in Silver)
     title    regex (case-insensitive) on the sheet title (the text of rows 1-3)
     columns  [[group_code, header regex], ...]: the value columns read, by their header path (the header rows'
              texts above the column, each carried to the right over its merged area, joined ' | '); '_T' is the
              table's total column; a column whose header matches no regex is not read, one that matches two fails
              the Silver unique test
     scope    optional fixed scope ('all' or 'private_farms'); default from the sheet's subtitle (row 4 or 5):
              'OGÓŁEM' -> all, 'W TYM GOSPODARSTWA INDYWIDUALNE' -> private_farms (each table is printed twice, the
              second time for private farms only, on a sheet named '... (dok.)')
     period   the reference year (census year)
   Layout: the header starts at the row whose column 1 is 'Wyszczególnienie' and ends above the first unit line;
   the column whose header is 'Specification' holds the English label of each row and closes the value columns.
   Rows of the body, by column 1 (Polish label, spaces collapsed, trailing dot leaders removed):
   - value row: a number or a GUS symbol in a value column;
   - unit line: no value, label 'w liczbach bezwzględnych' (number), 'w hektarach' (ha), 'w sztukach' (heads, or
     pieces when the English text says 'units'), 'w kilogramach' (kg), 'w tysiącach AWU' (thousand_awu), 'w tysiącach
     osób' (thousand_persons), 'w tysiącach euro' (thousand_eur); it sets the unit of the value rows below it, with
     three corrections by the heading: 'Powierzchnia ...' under 'w liczbach bezwzględnych' is ha (the private-farms
     sheet of TABL. 4 drops one 'w hektarach' line), '... w sztukach dużych' is lsu (livestock units), 'Zużycie NPK
     na 1 ha ...' in kg is kg_per_ha;
   - heading: no value and an English label in the Specification column; three kinds:
       prefix     starts with a lower-case letter, does not end with ':' and the next row is a value row: the first
                  line of that row's label ('podstawowe nieukończone i bez' + 'wykształcenia szkolnego', 'w tym' +
                  'agroturystyki'); it applies to that row only
       main       starts with an upper-case letter: the context of the value rows below it; consecutive main
                  headings (no value row between them) are joined with ' > '; a main heading after a value row
                  starts a new context
       sub        any other heading ('osoby w wieku:'): applies to the value rows printed right below it, up to
                  the next empty row
   - anything else (chapter titles, their English lines, footnotes) is not read.
   item_path = context [> sub] > [prefix ]label, without the headings' closing ':' (item_path_en the same from the
   English labels).
   An item path printed on more than one row of one table, scope and unit (the same label under the same
   headings, told apart in print only by a value row above it) is ambiguous: decided per printed row, not per cell,
   so a copy whose cell in some column is empty still makes the other copy's cell ambiguous; every cell of those
   rows is kept with ambiguous = true and no value is loaded to Gold from it (the trial counts these rows).
   Values: as stored; GUS symbols as in gus_table_values ('-' magnitude zero: value 0, ok; a stored 0: below_half_unit;
   '.' missing, '#' confidential, 'x' not applicable: no value; other text: unparsed, no value). #}

{% macro gus_matrix_values(relation, specs) %}
    with specs (table_code, title_regex, scope_code, period_year) as (
        values
        {%- for s in specs %}
        (
            '{{ s.table }}', '{{ s.title }}', {{ "'" ~ s.scope ~ "'" if s.scope else 'cast(null as varchar)' }},
            {{ s.period }}
        ){{ "," if not loop.last }}
        {%- endfor %}
    ),

    spec_columns (table_code, group_code, header_regex) as (
        values
        {%- for s in specs %}{% set outer = loop %}{% for c in s.columns %}
        ('{{ s.table }}', '{{ c[0] }}', '{{ c[1] }}'){{ "," if not (outer.last and loop.last) }}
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
            txt in ('-', '.', '#', 'x', 'X') as is_symbol
        from cells
    ),

    titles as (
        select entity, member, sheet_name, string_agg(txt, ' ' order by row_number, column_number) as title
        from flagged
        where row_number <= 3
        group by all
    ),

    subtitles as (
        select entity, member, sheet_name, string_agg(upper(txt), ' ' order by row_number) as subtitle
        from flagged
        where row_number between 4 and 5 and column_number = 1
        group by all
    ),

    matched as (
        select
            t.entity, t.member, t.sheet_name, s.table_code, s.period_year,
            coalesce(
                s.scope_code,
                case
                    when regexp_matches(replace(st.subtitle, ' ', ''), '^WTYMGOSPODARSTWAINDYWIDUALNE') then 'private_farms'
                    when regexp_matches(replace(st.subtitle, ' ', ''), '^OGÓŁEM') then 'all'
                end
            ) as scope_code
        from titles as t
        inner join specs as s on regexp_matches(t.title, '(?i)' || s.title_regex)
        left join subtitles as st using (entity, member, sheet_name)
    ),

    sheet_cells as (
        select c.*, m.table_code, m.period_year, m.scope_code
        from flagged as c
        inner join matched as m using (entity, member, sheet_name)
    ),

    labels as (
        select
            entity, member, sheet_name, row_number,
            {{ gus_matrix_label('txt') }} as label
        from sheet_cells
        where column_number = 1 and txt <> ''
    ),

    header_start as (
        select entity, member, sheet_name, min(row_number) as first_header_row
        from labels
        where regexp_matches(label, '^(?i)wyszczególnienie')
        group by all
    ),

    unit_lines as (
        select
            l.entity, l.member, l.sheet_name, l.row_number,
            case
                when regexp_matches(l.label, '^(?i)w liczbach bezwzględnych') then 'number'
                when regexp_matches(l.label, '^(?i)w hektarach') then 'ha'
                when regexp_matches(l.label, '^(?i)w sztukach') and regexp_matches(l.label, '(?i)units') then 'pieces'
                when regexp_matches(l.label, '^(?i)w sztukach') then 'heads'
                when regexp_matches(l.label, '^(?i)w kilogramach') then 'kg'
                when regexp_matches(l.label, '^(?i)w tysiącach AWU') then 'thousand_awu'
                when regexp_matches(l.label, '^(?i)w tysiącach osób') then 'thousand_persons'
                when regexp_matches(l.label, '^(?i)w tysiącach euro') then 'thousand_eur'
                else 'unknown: ' || l.label
            end as unit_code
        from labels as l
        inner join header_start as h using (entity, member, sheet_name)
        where l.row_number > h.first_header_row and regexp_matches(l.label, '^(?i)w (liczbach|hektarach|sztukach|kilogramach|tysiącach|odsetkach)')
    ),

    body_start as (
        select entity, member, sheet_name, min(row_number) as first_body_row
        from unit_lines
        group by all
    ),

    spec_column as (
        select c.entity, c.member, c.sheet_name, min(c.column_number) as spec_col
        from sheet_cells as c
        inner join header_start as h using (entity, member, sheet_name)
        inner join body_start as b using (entity, member, sheet_name)
        where c.row_number between h.first_header_row and b.first_body_row - 1 and regexp_matches(c.txt, '^(?i)specifica')
        group by all
    ),

    header_cells as (
        select c.entity, c.member, c.sheet_name, c.row_number, c.column_number, c.txt
        from sheet_cells as c
        inner join header_start as h using (entity, member, sheet_name)
        inner join body_start as b using (entity, member, sheet_name)
        inner join spec_column as sc using (entity, member, sheet_name)
        where
            c.row_number between h.first_header_row and b.first_body_row - 1
            and c.column_number > 1 and c.column_number < sc.spec_col and c.txt <> ''
    ),

    header_rows as (
        select distinct entity, member, sheet_name, row_number from header_cells
    ),

    value_columns as (
        select distinct c.entity, c.member, c.sheet_name, c.column_number
        from sheet_cells as c
        inner join spec_column as sc using (entity, member, sheet_name)
        where c.column_number > 1 and c.column_number < sc.spec_col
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
        select hp.entity, hp.member, hp.sheet_name, hp.column_number, hp.header_path, sc.group_code
        from header_paths as hp
        inner join matched as m using (entity, member, sheet_name)
        inner join spec_columns as sc
            on m.table_code = sc.table_code and regexp_matches(hp.header_path, '(?i)' || sc.header_regex)
    ),

    body_rows as (
        select
            l.entity, l.member, l.sheet_name, l.row_number, l.label,
            {{ gus_matrix_label('en.txt') }} as label_en,
            exists (
                select 1 from sheet_cells as v
                inner join value_columns as vc using (entity, member, sheet_name, column_number)
                where v.entity = l.entity and v.member = l.member and v.sheet_name = l.sheet_name
                    and v.row_number = l.row_number and (v.is_number or v.is_symbol)
            ) as has_value,
            u.row_number is not null as is_unit
        from labels as l
        inner join body_start as b using (entity, member, sheet_name)
        inner join spec_column as sc using (entity, member, sheet_name)
        left join sheet_cells as en
            on l.entity = en.entity and l.member = en.member and l.sheet_name = en.sheet_name
            and l.row_number = en.row_number and en.column_number = sc.spec_col and en.txt <> ''
        left join unit_lines as u
            on l.entity = u.entity and l.member = u.member and l.sheet_name = u.sheet_name
            and l.row_number = u.row_number
        where l.row_number >= b.first_body_row
    ),

    typed as (
        select
            r.*,
            case
                when r.has_value then 'value'
                when r.is_unit then 'unit'
                when r.label_en is null then 'other'
                when regexp_matches(r.label, '^[a-ząćęłńóśźż]') and not regexp_matches(r.label, ':$')
                    and coalesce(lead(r.has_value) over w, false)
                    and lead(r.row_number) over w = r.row_number + 1 then 'prefix'
                when regexp_matches(r.label, '^[A-ZĄĆĘŁŃÓŚŹŻ]') then 'main'
                else 'sub'
            end as row_kind,
            -- value rows above the row: main headings with the same count form one run (one context)
            count(*) filter (where r.has_value) over (
                partition by r.entity, r.member, r.sheet_name order by r.row_number
                rows between unbounded preceding and 1 preceding
            ) as values_above,
            -- rows printed without an empty row between them share run_id
            r.row_number - row_number() over w as run_id
        from body_rows as r
        window w as (partition by r.entity, r.member, r.sheet_name order by r.row_number)
    ),

    main_runs as (
        select
            entity, member, sheet_name, values_above,
            min(row_number) as run_start,
            string_agg(label, ' > ' order by row_number) as context,
            string_agg(label_en, ' > ' order by row_number) as context_en
        from typed
        where row_kind = 'main'
        group by all
    ),

    subs as (
        select entity, member, sheet_name, row_number, run_id, label, label_en from typed where row_kind = 'sub'
    ),

    prefixes as (
        select entity, member, sheet_name, row_number + 1 as value_row, label, label_en from typed where row_kind = 'prefix'
    ),

    units as (
        select entity, member, sheet_name, row_number, unit_code from unit_lines
    ),

    items as (
        select
            v.entity, v.member, v.sheet_name, v.row_number,
            case
                -- the private-farms sheet of TABL. 4 drops the 'w hektarach' line above 'Powierzchnia upraw trwałych:'
                when u.unit_code = 'number' and regexp_matches(mr.context, '^(Średnia )?Powierzchnia') then 'ha'
                -- livestock units: 'w sztukach' above 'Pogłowie zwierząt gospodarskich w sztukach dużych'
                when regexp_matches(mr.context, 'sztukach dużych') then 'lsu'
                -- 'w kilogramach' above 'Zużycie NPK na 1 ha użytków rolnych': kilograms per hectare
                when u.unit_code = 'kg' and regexp_matches(mr.context, 'na 1 ha') then 'kg_per_ha'
                else u.unit_code
            end as unit_code,
            mr.context, mr.context_en,
            case when s.row_number > mr.run_start and s.run_id = v.run_id then s.label end as sub,
            case when s.row_number > mr.run_start and s.run_id = v.run_id then s.label_en end as sub_en,
            trim(coalesce(p.label || ' ', '') || v.label) as label,
            trim(coalesce(p.label_en || ' ', '') || coalesce(v.label_en, '')) as label_en
        from (select * from typed where row_kind = 'value') as v
        asof left join units as u
            on v.entity = u.entity and v.member = u.member and v.sheet_name = u.sheet_name and v.row_number > u.row_number
        asof left join main_runs as mr
            on v.entity = mr.entity and v.member = mr.member and v.sheet_name = mr.sheet_name
            and v.row_number > mr.run_start
        asof left join subs as s
            on v.entity = s.entity and v.member = s.member and v.sheet_name = s.sheet_name and v.row_number > s.row_number
        left join prefixes as p
            on v.entity = p.entity and v.member = p.member and v.sheet_name = p.sheet_name and v.row_number = p.value_row
    ),

    paths as (
        select
            i.*,
            -- a heading's closing ':' is printed on some sheets and not on others: left out of the path
            regexp_replace(concat_ws(' > ', i.context, i.sub, i.label), '\s*:( > |$)', '\1', 'g') as item_path,
            regexp_replace(
                concat_ws(' > ', i.context_en, i.sub_en, nullif(i.label_en, '')), '\s*:( > |$)', '\1', 'g'
            ) as item_path_en
        from items as i
    ),

    picked as (
        select
            m.table_code, m.scope_code, m.period_year, p.unit_code, p.item_path, p.item_path_en,
            rc.group_code, rc.header_path, p.entity, p.member, p.sheet_name, p.row_number, rc.column_number
        from paths as p
        inner join matched as m using (entity, member, sheet_name)
        inner join read_columns as rc using (entity, member, sheet_name)
    ),

    -- the printed rows of each item path (per row, not per cell: a copy with an empty cell still counts)
    printed as (
        select
            table_code, scope_code, unit_code, item_path, period_year,
            count(distinct concat_ws('|', entity, member, sheet_name, row_number)) > 1 as ambiguous
        from picked
        group by all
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
        c.value_text,
        case
            when c.is_number then cast(c.txt as double)
            when c.txt = '-' then 0.0
        end as value,
        case
            when c.is_number and cast(c.txt as double) = 0 then 'below_half_unit'
            when c.is_number or c.txt = '-' then 'ok'
            when c.txt = '#' then 'confidential'
            when c.txt = '.' then 'missing'
            when lower(c.txt) = 'x' then 'not_applicable'
            else 'unparsed'
        end as cell_status,
        r.ambiguous,
        c.source_version,
        c.raw_sha256
    from picked as p
    inner join printed as r using (table_code, scope_code, unit_code, item_path, period_year)
    inner join sheet_cells as c
        on p.entity = c.entity and p.member = c.member and p.sheet_name = c.sheet_name
        and p.row_number = c.row_number and p.column_number = c.column_number
{% endmacro %}

{# a label as printed, spaces collapsed, dot leaders and footnote markers ('a)', 'b) :') removed (a marker is
   only taken when the label has no '(' of its own) #}
{% macro gus_matrix_label(column) %}
    nullif(trim(case
        when contains({{ column }}, '(') then regexp_replace({{ column }}, '[.…]{2,}', '', 'g')
        else regexp_replace(regexp_replace({{ column }}, '[.…]{2,}', '', 'g'), '\s*[a-e]\)\s*(:?)\s*$', '\1')
    end), '')
{% endmacro %}
