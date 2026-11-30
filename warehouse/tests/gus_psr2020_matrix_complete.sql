-- GUS PSR 2020 part 1 characteristics matrices (warehouse/macros/gus_matrix.sql): the one-off workbook must give
-- exactly the tables x scopes read on 30 Nov 2026 (#2922), each with all its columns (groups), its items (distinct
-- item paths that are not ambiguous), its rows and no more ambiguous rows than then. A title, header, unit line or
-- heading that stops matching, or a layout that loses or doubles rows, fails here.
-- One test per Silver model (a test reading another source's table would fail that source's first runs).
with expected (table_code, scope_code, n_groups, n_items, n_rows, max_ambiguous) as (
    values
    ('tabl_03', 'all', 3, 98, 294, 0),
    ('tabl_03', 'private_farms', 3, 109, 333, 6),
    ('tabl_04', 'all', 11, 448, 4905, 0),
    ('tabl_04', 'private_farms', 11, 477, 5598, 352),
    ('tabl_05', 'all', 3, 98, 294, 0),
    ('tabl_05', 'private_farms', 3, 111, 333, 0),
    ('tabl_06', 'all', 7, 95, 642, 0),
    ('tabl_07', 'private_farms', 9, 103, 927, 0),
    ('tabl_08', 'private_farms', 3, 110, 330, 0),
    ('tabl_09', 'all', 12, 110, 1320, 0),
    ('tabl_11', 'all', 11, 121, 1323, 0),
    ('tabl_11', 'private_farms', 11, 134, 1464, 0),
    ('tabl_12', 'all', 10, 123, 1230, 0),
    ('tabl_12', 'private_farms', 10, 136, 1359, 0)
),

found as (
    select
        table_code,
        scope_code,
        count(distinct group_code) as n_groups,
        count(distinct item_path) filter (where not ambiguous) as n_items,
        count(*) as n_rows,
        count(*) filter (where ambiguous) as n_ambiguous
    from {{ ref('gus_psr2020_matrix') }}
    group by all
)

select
    coalesce(e.table_code, f.table_code) as table_code,
    coalesce(e.scope_code, f.scope_code) as scope_code,
    e.n_groups as expected_groups,
    f.n_groups,
    e.n_items as expected_items,
    f.n_items,
    e.n_rows as expected_rows,
    f.n_rows,
    e.max_ambiguous,
    f.n_ambiguous
from expected as e
full outer join found as f on e.table_code = f.table_code and e.scope_code = f.scope_code
where
    e.table_code is null
    or f.table_code is null
    or f.n_groups <> e.n_groups
    or f.n_items <> e.n_items
    or f.n_rows <> e.n_rows
    or f.n_ambiguous > e.max_ambiguous
