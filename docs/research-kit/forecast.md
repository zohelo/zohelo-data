# A simple forecast

    python -m warehouse.kit.forecast kit.zip wages PL

## Question

What comes next if everything goes on as before, and is this better than the simplest guess, the last known value?

## Method

The trend and the season of the past are carried on. To see what this is worth, the last year is set aside, forecast
from the years before it, and compared with what really happened. The error is the mean distance from the true values.
The same is done for the simplest guess. The range holds 80 of 100 values if the future is as restless as the past.

## Data

One monthly variable of a kit file with at least five years, or a quarterly one with at least six, for one area.

## Limits

It knows nothing but the series itself: no law, no election, no crisis. One year of comparison is a small test. When
the program says "Worse than the last value. Do not use.", then do not use it.

## Result

The program answers with the two errors, such as "error 1.2, simplest guess 1.9", and draws the forecast with its range
into the file forecast.svg.
