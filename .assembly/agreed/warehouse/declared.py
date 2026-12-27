"""Where a new Gold table of dbt states its limit of rows (OPER-032): in the description file beside the model,

    models:
      - name: dim_activity
        config: {meta: {rows_at_most: 5000}}

A limit above 1,000,000 also needs `rows_exception: "#<issue>"` there. No other file names the table:
warehouse/declared.py finds it in the program files, `gold()` lists it and `full_rebuild()` gives {"dim_activity":
{"rows": 5000}}.
"""
