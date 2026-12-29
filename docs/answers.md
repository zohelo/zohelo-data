# Answers in plain words

The owner reports a problem or a wish with a form on GitHub. The answer is a comment under that issue. It can be read
without knowing how the platform is built.

## The three parts

Every answer has these headings, in this order:

1. **What was found**: what is the matter, since when, and which numbers or pages it touches.
2. **What will happen**: what Claude does about it, and by which day the owner sees it.
3. **What you have to do**: the one step the owner takes, with its link. When there is none, the part says "Nothing."

An answer has at most ten sentences. A number has its unit, a day is written as a day ("24 Dec"), and a guess is called a
guess. `python -m ops.checks.plain_answer <file>` checks the parts and the words before the answer is sent.

## Words that are not used

| Technical word | Plain words |
|---|---|
| idempotent | can be repeated without harm |
| pipeline | the daily work on the data |
| workflow | a program that runs on GitHub |
| job | a part of the run |
| cron | the time at which it starts by itself |
| commit | a saved change |
| branch | a copy in which a change is prepared |
| merge | taking a change in |
| pull request | a proposed change |
| deploy | putting it live |
| repository | the place where the programs are kept |
| bucket | the storage for files |
| landing | the original files |
| bronze | the tables as published |
| silver | the clean tables |
| snapshot | the state of one day |
| schema | the columns of a table |
| parse | read |
| endpoint | an address that programs read |
| payload | what was sent |
| timeout | no answer in time |
| exception | an error in the program |
| stack trace | the report of the error |
| null | no value |
| token | a key |
| cache | a copy kept for speed |
| backfill | loading the older years |
| refactoring | tidying up the program without changing what it does |
| edge case | a rare case |
| regression | something that worked before and does not now |
