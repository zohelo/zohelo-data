{# NBP senior loan officer opinion survey (register PLG-044, "Situation on the credit market"): every value of the sheet
   'Time series' of the net-percentage workbook (source-net.xlsx, entity credit_survey_net) and the diffusion-index
   workbook (source-dif.xlsx, entity credit_survey_dif) in bronze.nbp_banking_cells, newest Landing copy.
   Grain: statistic_code x question_no x item_code x period_date (one survey a quarter).
   Layout (layout probe 46553206750, files of 26 Oct 2026; both files have the same rows and columns):
   - two header rows, found by their text in column 2: 'Quarter which questions about the predictions (P) refer to'
     and 'Quarter which questions about the state (S) refer to'; each holds, from column 3 on, one quarter per survey
     as text 'Qn.YYYY' (the state quarter from Q4.2003, the prediction quarter one later). Each survey is dated by
     its prediction quarter and the state quarter is the one before it, checked against the state row's text: the
     only column where they differ is the survey of April 2020 (prediction Q2.2020, state printed 'Q1.2019' between
     Q4.2019 and Q2.2020, a typo for Q1.2020), allowed by name; any other difference is 'misdated';
   - below, column 2 holds a sector line ('Corporate sector:', 'Household sector:'), a question line
     ('Q.1: Credit standards (S)', ...; the (S)/(P) mark says which header row dates it) and under each question its
     items (loan types, terms or factors), one row each, the values from column 3 on;
   - the values are stored as fractions with the format 0.0000 (-0.0668 = a net percentage of -6.68), as published;
     never rescaled. Zeros are printed by NBP (no easing or tightening on balance) and kept; an empty cell is no row.
   The question number and its horizon come from the question line's text (question_no 1-17; horizon S or P from the
   mark, and S for Q.3, which has none and asks about the last three months, as the sheet 'Questions and
   definitions' states); the item from its own text (item_code, a slug of the text; not the row position). The sheet
   repeats item texts across questions ('Other factors'), never within one; the grain test fails if it did.
   cell_status 'ok', 'unparsed' (text in a value cell), 'unplaced' (a number in a column without a survey quarter,
   or in a row outside a question) or 'misdated' (a column without a 'Qn.YYYY' prediction quarter, or whose state
   quarter is not the one before it, but for the April 2020 typo);
   all but 'ok' fail accepted_values. #}
with cells as (
    select
        entity,
        row_number,
        column_number,
        trim(regexp_replace(value_text, '\s+', ' ', 'g')) as txt,
        try_cast(trim(value_text) as double) as number_value,
        source_version,
        raw_sha256
    from ({{ xlsx_newest_cells(source('nbp_banking', 'nbp_banking_cells')) }})
    where entity in ('credit_survey_net', 'credit_survey_dif') and sheet_name = 'Time series'
),

header_rows as (
    select
        entity,
        min(case when starts_with(lower(txt), 'quarter which questions about the predictions') then row_number end)
            as p_row,
        min(case when starts_with(lower(txt), 'quarter which questions about the state') then row_number end) as s_row
    from cells
    where column_number = 2
    group by all
),

quarters as (  -- one survey per column: the quarter its state (S) and prediction (P) questions refer to
    select
        c.entity,
        c.column_number,
        max(case when c.row_number = h.s_row then c.txt end) as s_text,
        max(case when c.row_number = h.p_row then c.txt end) as p_text
    from cells as c
    inner join header_rows as h on c.entity = h.entity
    where c.column_number > 2 and c.row_number in (h.s_row, h.p_row)
    group by all
),

prediction_quarters as (
    select
        entity,
        column_number,
        s_text,
        p_text,
        make_date(
            cast(regexp_extract(p_text, '^Q[1-4]\.(\d{4})$', 1) as integer),
            cast(regexp_extract(p_text, '^Q([1-4])\.\d{4}$', 1) as integer) * 3 - 2,
            1
        ) as p_quarter
    from quarters
),

survey_columns as (  -- dated by the prediction row; the state quarter is the one before it (see the header note)
    select
        entity,
        column_number,
        s_text,
        p_text,
        p_quarter,
        cast(p_quarter - interval 3 month as date) as s_quarter,
        coalesce(
            s_text <> concat('Q', quarter(p_quarter - interval 3 month), '.', year(p_quarter - interval 3 month))
            and not (p_text = 'Q2.2020' and s_text = 'Q1.2019'),
            true
        ) as is_misdated
    from prediction_quarters
),

labels as (  -- column 2 below the header rows: sector lines, question lines, item lines
    select
        c.entity,
        c.row_number,
        c.txt,
        regexp_extract(c.txt, '^Q\.(\d+):', 1) as question_text_no,
        lower(c.txt) in ('corporate sector:', 'household sector:') as is_sector
    from cells as c
    inner join header_rows as h on c.entity = h.entity
    where c.column_number = 2 and c.row_number > greatest(h.s_row, h.p_row) and c.txt <> ''
),

questions as (
    select
        entity,
        row_number,
        txt as question_label,
        cast(question_text_no as integer) as question_no,
        case
            when ends_with(txt, '(P)') then 'P'
            when ends_with(txt, '(S)') then 'S'
            when question_text_no = '3' then 'S'
        end as horizon,
        lead(row_number) over (partition by entity order by row_number) as next_question_row
    from labels
    where question_text_no <> ''
),

items as (
    select
        l.entity,
        l.row_number,
        l.txt as item_label,
        trim(regexp_replace(lower(l.txt), '[^a-z0-9]+', '_', 'g'), '_') as item_code,
        q.question_no,
        q.question_label,
        q.horizon
    from labels as l
    left join questions as q
        on
            l.entity = q.entity
            and l.row_number > q.row_number
            and l.row_number < coalesce(q.next_question_row, 1000000)
    where l.question_text_no = '' and not l.is_sector
),

data_cells as (
    select
        c.entity,
        c.row_number,
        c.column_number,
        c.txt,
        c.number_value,
        c.source_version,
        c.raw_sha256
    from cells as c
    inner join header_rows as h on c.entity = h.entity
    where c.row_number > greatest(h.s_row, h.p_row) and c.column_number > 2 and c.txt <> ''
)

select
    case d.entity when 'credit_survey_net' then 'net' when 'credit_survey_dif' then 'diffusion' end as statistic_code,
    i.question_no,
    i.question_label,
    i.horizon,
    i.item_code,
    i.item_label,
    'share' as unit_code,
    'Q' as frequency,
    s.s_text as survey_state_quarter,
    case i.horizon when 'S' then s.s_quarter when 'P' then s.p_quarter end as period_date,
    case i.horizon
        when 'S' then strftime(s.s_quarter, '%Y') || 'Q' || cast(quarter(s.s_quarter) as varchar)
        when 'P' then strftime(s.p_quarter, '%Y') || 'Q' || cast(quarter(s.p_quarter) as varchar)
    end as period_label,
    case i.horizon when 'S' then s.s_text when 'P' then s.p_text end as period_text,
    d.number_value as value,
    case
        when i.question_no is null or s.column_number is null or i.horizon is null then 'unplaced'
        when s.p_quarter is null or s.is_misdated then 'misdated'
        when d.number_value is not null then 'ok'
        else 'unparsed'
    end as cell_status,
    d.txt as value_text,
    d.row_number as source_row,
    d.column_number as source_column,
    d.entity,
    d.source_version,
    d.raw_sha256
from data_cells as d
left join items as i on d.entity = i.entity and d.row_number = i.row_number
left join survey_columns as s on d.entity = s.entity and d.column_number = s.column_number
