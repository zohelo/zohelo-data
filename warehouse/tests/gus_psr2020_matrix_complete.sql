-- GUS PSR 2020 national tables: the part 1 characteristics matrices (warehouse/macros/gus_matrix.sql), part 1 TABL. 2
-- and 10 and the national tables of the "Raport z wyników" annex (explicit row lists, warehouse/macros/gus_grid.sql).
-- The one-off workbooks must give exactly the tables x scopes read on 30 Nov and 1 Dec 2026 (#2922), each with all its
-- groups (row and column breakdowns), its items (distinct item paths that are not ambiguous), its rows (every named
-- row x read column x year) and no more ambiguous rows than then. A title, header, block line or label that stops
-- matching, or a layout that loses or doubles rows, fails here.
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
    ('tabl_12', 'private_farms', 10, 136, 1359, 0),
    ('tabl_02', 'all', 20, 14, 66, 0),
    ('tabl_02', 'private_farms', 20, 14, 66, 0),
    ('tabl_10', 'all', 78, 1, 78, 0),
    ('tabl_10', 'private_farms', 78, 1, 78, 0),
    ('aneks_01', 'all', 14, 1, 28, 0),
    ('aneks_01', 'private_farms', 14, 1, 28, 0),
    ('aneks_02', 'all', 56, 1, 112, 0),
    ('aneks_09', 'all', 1, 13, 26, 0),
    ('aneks_09', 'private_farms', 1, 13, 26, 0),
    ('aneks_10', 'all', 154, 1, 308, 0),
    ('aneks_14', 'all', 1, 9, 18, 0),
    ('aneks_14', 'private_farms', 1, 9, 18, 0),
    ('aneks_15', 'all', 98, 1, 196, 0),
    ('aneks_19', 'all', 1, 6, 18, 0),
    ('aneks_19', 'private_farms', 1, 6, 18, 0),
    ('aneks_20', 'all', 84, 1, 180, 0),
    ('aneks_25', 'all', 1, 15, 30, 0),
    ('aneks_25', 'private_farms', 1, 15, 30, 0),
    ('aneks_28', 'all', 1, 13, 26, 0),
    ('aneks_28', 'private_farms', 1, 13, 26, 0),
    ('aneks_29', 'all', 98, 1, 196, 0),
    ('aneks_33', 'all', 70, 1, 140, 0)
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
