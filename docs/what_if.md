# What would a change bring?

**Little.** Half of the items booked in May and June 2018 were cleared within 45 days. The
simulation says that these changes save, on average:

| Change | Days saved per item |
|---|---:|
| A second payment run each week | 1.6 to 1.7 |
| Payment blocks released within two days | 1.0 to 2.9 |
| Both | 2.7 to 4.6 |

Each range covers three assumed payment terms (30, 60 and 90 days) and the 95% intervals, which
come from drawing whole vendors again.

## Does the simulation behave like the real process?

It learned from 53,311 items booked from January to April and was checked on 34,094 items booked in May
and June. The limit was fixed beforehand: the median and the 90th percentile must be within 10%.

| Assumed term | Median | 90th percentile | Largest error |
|---|---:|---:|---:|
| Real | 45.0 | 99.0 | |
| 30 days | 48.9 | 100.2 | 8.6% |
| 60 days | 48.1 | 99.9 | 6.7% |
| 90 days | 47.9 | 99.9 | 6.4% |

It passed, but it is always a little too slow.

## How it works

An item can be cleared once its invoice is booked and its block is released, not before its assumed
due date, and only when a payment run comes. Everything else is borrowed from a random earlier item
of the same vendor: the weekday of the run, and how long it waited for unknown reasons.

## What to keep in mind

- A second run halves the wait for the next run. Its result is close to simple arithmetic: half of 3.5 days.
- The block result assumes that a block really holds the item back. The
  [like-for-like comparison](bottleneck_report.md) calls that effect uncertain. Read it as an upper guess.
- Vendors might react to a change, for example with new payment terms. The simulation cannot know that.
- Days saved are not money saved.

Repeat it with `python -m mining.what_if`.
