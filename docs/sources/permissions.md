# Permissions to ask for

Some publishers allow their data to be shown only after they have said yes. These questions are one list,
[`ingestion/common/permissions.yaml`](../../ingestion/common/permissions.yaml), so that they can be sent in one
sitting. The platform never sends anything: no mail and no form.

See the list with the name of each publisher:

```
python -m ingestion.common.permissions
```

## What to do with one entry

1. Open the page of the entry and find the contact named there.
2. Send the question as it stands in the list.
3. Write the day under `asked`.
4. When the answer comes, write its words under `answer`. A refusal begins with `no`.
5. After a yes, write the terms of the source into the list of terms: a row in `warehouse/seed_rows/licence/` and its
   key in `warehouse/seed_rows/source/<source>.csv`. Until then the check of a pull request reminds of it.

## When an entry is added

A source that waits for a permission has the line `waits_for: permission` in its file in `ingestion/register/`. The
check of a pull request refuses it while it is not on the list. An entry names the files of the register, what we want
to do, one exact question and the page with the contact.
