# If the product ends

What to do, in this order, when zohelo-data is closed. Nothing is lost before part 3: until then everything can be
started again. The owner decides each part.

## 1. Take everything out

Start `python -m ops.runs.take_out <folder>` on a machine with enough room; Ops `platform_inventory` says how many GB
there are. For every source the folder then holds

- `tables/`: each table as a Parquet file, which DuckDB, Python, R and Excel (Power Query) open;
- `originals/`: the files as the publisher gave them, each with its receipt (address, time, SHA-256);
- `description.csv`: every column of the tables in words.

`shared/` holds the tables that belong to no single source, such as the shared dimensions and facts. The code and the
documents are in Git: `git clone --mirror` takes them with their history. The terms of the publishers stay valid for the
copy; they are in the shared table `licence`.

A run that stops goes on where it stopped when it is started again.

**Check.** The last line for every source gives its tables and files. Their sums equal those of `platform_inventory`, and
one table of each layer opens in another program.

## 2. Stop every scheduled run

These start by themselves:

- `line.yml`: the assembly line. Start the workflow **line stop** with `stop`.
- `pipeline.yml`: GitHub's own start of the source runs. Turn the workflow off.
- `ops.yml`: upkeep, daily and weekly steps. Turn the workflow off.
- `branch-cleanup.yml`: removes merged branches. Turn the workflow off.
- `zohelo-scheduler`: the clock, a Worker at Cloudflare. Ops `scheduler_trigger pause`, before `ops.yml` is turned off.

A workflow is turned off with `gh workflow disable <file>` or on its page under Actions. Dependabot opens pull requests
by itself too: remove `.github/dependabot.yml`. Other products that read the published files stop getting new ones; tell
their readers first.

**Check.** Two days later Actions shows no run that is younger than the stop, and `gh workflow list --all` shows the four
workflows as disabled.

## 3. End the paid service

Only Cloudflare R2 costs money: the storage and the requests to the table catalogue. This part cannot be undone. Do it
only after the check of part 1.

1. Turn the table catalogue of the lakehouse bucket off.
2. Empty and delete the buckets (Landing with the Archive, and the lakehouse).
3. End the R2 subscription in the account of Cloudflare under Billing.
4. Delete the Pages project of the portal, its Access application and the Worker `zohelo-scheduler`; they are free, but
   they would show an empty portal.
5. Delete the keys: the secrets and variables `STORAGE_*` and `PLATFORM_*` in the organisation at GitHub, when no other
   product uses them.

**Check.** The next invoice of Cloudflare is the last one with an amount, and the one after it is zero.
