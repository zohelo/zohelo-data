# The product
zohelo-data fetches public data about Poland, keeps the original files, cleans them and publishes tables. Python 3.12, DuckDB, dbt.

Layers in order, each reads only the one before it: Landing (original files), Bronze (tables as published), Silver (clean tables), Gold (facts and dimensions), Published (files for websites).

- `ingestion/`: sources, fetching, loading. `ingestion/register/<id>.yaml`: one file per source, read only through `ingestion/common/register.py`.
- `warehouse/`: Silver and Gold. `portal/`: the website of the data. `ops/`: checks and care. `docs/`: how it works.
- A proof under `ops/proof/` holds the scenarios. It is written by the architect and may not be changed.

# Code rules
- Only the files the issue names. No new package.
- Every module starts with a docstring that says what it does. Every function has type hints on all parameters and on the result, and a docstring of one line when other modules may call it. Write what a container holds: `dict[str, Any]`, never a bare `dict`; `errors: list[str] = []`.
- `.get()` may give nothing. Check a value first, for example `if not isinstance(days, int) or days < 1:`, and use it only after that; never `int(entry.get(...))`. After a check elsewhere read it as `entry["key"]`.
- All imports stand at the top of the module. One exception: `run.py schedule` loads every `ingestion/to_landing/<source>/__init__.py` on a machine with only `requests` and `yaml`, so such a file imports its own parts, `ingestion/common/r2.py` and any other package inside the function that needs them. Where a file already does this, leave it so and do the same.
- `zip(..., strict=True)`, always. A request names its `timeout`.
- A `steps.yaml` holds one line for each step: `<step>: <module>:<function>`, for example `kit.neighbours: warehouse.kit.neighbours:main`, or, with a time or a place, `<step>: {run: "<module>:<function>", when: daily}` or `{run: "<module>:<function>", after: gold.publish}`. The function takes no input and answers None or a number; 0 is a good end.
- A name with `password`, `secret` or `token` in it is never given a text in the code or as a default: the lint takes it for a key.
- Lines up to 120 characters, double quotes, imports sorted by module name. The order of a module: its docstring, `from __future__ import annotations`, the other imports, constants, functions. The docstring and the comments of an existing file stay, unless they are no longer true.
- A function stays under 40 lines, has at most 5 parameters (more only where the agreed names or the check say so) and at most 8 `if`, `for`, `while` or `except` in it, and does one thing. Plan the helper functions before you write; `main` only reads the options and calls one function for each command. A value someone may want to adjust stands at the top of the module with a name.
- Read YAML with `yaml.safe_load`, files with `encoding="utf-8"`. Never catch an error without naming it, and never write `except Exception`: name what can happen there, for example `except (OSError, ValueError, ClientError) as fault:`. Never hide a fault.
- JSON is made only by `json.dumps(value, separators=(",", ":"))`, never by hand and never by printing a dict.
- A new command starts with `argparse`; look at `main` of `ops/source_status.py` for how.
- A `.tsx` file never imports `React` only to write JSX (`"jsx": "react-jsx"`), and there is no name `JSX`: leave the result type of a component away, `export default function Waiting({ what }: { what: string }) {`. Every import, name and parameter is used. The router is the package `react-router`; there is no `react-router-dom`.
- A SQL file holds lines of at most 120 characters: break a long line after a comma.
- A new Gold table is a model in `warehouse/models/gold/` with a description file beside it (`_<name>.yml`). There, under `config: {meta: {...}}`, stand `table_type` (`fact`, `conformed_dimension`, `source_dimension` or `bridge`, or what the check names) and `rows_at_most`, a round number above the rows expected; no other list is changed. Each column has a description, the keys the tests `not_null` and `unique`.
- A model reads other tables only through `{{ ref('model') }}`, also the clean tables of the group silver, which are models: `{{ ref('gtfs_gdansk_stops') }}`. `{{ source(...) }}` is only for raw tables and for the few names in warehouse/models/bronze/sources.yml. Never by their plain name.
- `ingestion/common/scheduler.py`, what it imports (`ops/runs/holds.py`) and `ingestion/to_landing/<source>/__init__.py` are loaded on a machine that has only requests and yaml: import everything else there inside the functions.
- SQL keywords are written small, every column of a join carries the short name of its table, and an expression gets its name with `as`.
- Where an example gives the exact words of a message or the order of its parts, write exactly these.
- No commented-out code, no unused import, no option nobody asked for.
- A document says in plain words what is true now. Change only the part the issue is about.

# What the outside looks like in a test
- GitHub is asked only with the package `requests`, storage only with a client of `ingestion/common/r2.py` (`s3()`, `catalog()`). The tests answer these two; anything else, such as `urllib`, gets no answer. A refusal is raised with `response.raise_for_status()`, never turned into an empty list.
- Two buckets: original files (`01_landing/`) are in `os.environ["STORAGE_LANDING_BUCKET_NAME"]`, everything else in `STORAGE_LAKEHOUSE_BUCKET_NAME`. A listing of the wrong one is empty, without an error.
- dbt reads a macro twice. While it only reads the project, `config.get(...)` and `graph` are empty, so whatever needs them stands inside `{% if execute %}`. In a macro only `modules.re`, `modules.datetime`, `modules.pytz` and `modules.itertools` exist: no file can be opened there, a query such as `select file from glob('...')` finds one.
- DuckDB: `db.execute(sql).fetchall()` or `.fetchone()`. What `db.sql(...)` gives has no `fetchone`. Rows have no order without `order by`. A `decimal` column gives `Decimal`, which cannot be multiplied with a `float`: change one of them first.
- `r2.catalog()` runs no SQL. A table is read with `r2.catalog().load_table("gold.dim_indicator").scan(row_filter="is_special = false", selected_fields=("measure_key", "unit_key")).to_arrow().to_pylist()`; a table that is missing raises `NoSuchTableError` of `pyiceberg.exceptions`.
- A program that adds to a kept file may see the same record twice; the second time changes nothing.
- `ingestion/common/workers.py`: an item is a name (a text), never a dict. The function that runs in the worker stands at the top of its module and gets the rows by `functools.partial(function, {name: row, ...})`; `ingestion/to_bronze/gus_dbw/entities.py` shows it.
- A name that a check prints is the one in the rows given to the test. Read the lists through the root or the arguments the test gives, never from the repository.
- A fault is never caught to give a good answer: when a query breaks or a file cannot be read, the program stops or answers "no" with the reason. "yes" means that the rule was really asked.
