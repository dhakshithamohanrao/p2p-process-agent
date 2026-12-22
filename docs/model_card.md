# Model card: early warning for stuck invoices

This page is written by `python -m early_warning.report` from the stored results.

## The result in short

**The product uses a simple rule, not the machine-learning model.** On 19 weeks that were
closed until every choice was fixed, LightGBM was right for 32.5 of 50
warnings a week. "Closest deadline first" was right for 27.2.
The gain is 5.4, with a 95% interval from -0.8 to
10.8, so it could be zero.
[Decision 003](decisions/003-what-stuck-means.md) said beforehand that the rule wins in that case.

![Right warnings per method, and promised against actual risk](images/early_warning.png)

| Method | Right of 50 | Stuck in the riskiest tenth |
|---|---:|---:|
| LightGBM | 32.5 | 69% |
| logistic regression | 31.6 | 68% |
| vendor late rate | 28.5 | 76% |
| closest deadline | 27.2 | 47% |
| random | 13.5 | 27% |
| highest value | 9.5 | 23% |

Against the vendor's past late rate, the comparison planned first, the gain is
4.1 (-0.5 to 8.3). In the riskiest
tenth of all open invoices, that rule is better than the model.

## What it is for

Every Monday it names up to 50 open invoices that a purchasing team should look at. An invoice is
stuck if it is not cleared 14 days after its vendor's usual date. It must not be used to judge
people, to judge vendors, or to pay automatically.

## Data

- BPI Challenge 2019, one company, 2018. 30,302 different invoices, seen
  169,397 times on the closed Mondays.
  27% of these views ended stuck.
- Each Monday uses only what was known that morning. A test changes all later events and checks that
  no earlier input changes.
- User IDs are not used.

## Weak points

- **It got worse on new weeks.** On the tuning weeks LightGBM had 39.4 of 50 and a gain of 5.2 over
  the same rule. On the closed weeks it ranged from 13 to 48.
- **December is harder:** 27.5 of 50, against
  34.8 before. The stuck share was
  35% instead of
  26%.
- **The score is not a probability.** Where it says 6%,
  15% got stuck. Where it says 94%, it was
  72%. This was already visible on the tuning weeks and is not solved.
- **The end of the log cuts off results.** In the last weeks only invoices with a near deadline can
  be judged, so these weeks look easier or harder than they were.
- **The reasons explain the score, not the cause.** They are SHAP values: they show which facts
  moved the score, not why an invoice is stuck.

| Earlier results of the vendor | Views | Promised by the model | Got stuck |
|---|---:|---:|---:|
| never seen | 726 | 30% | 32% |
| 1 to 9 results | 8,726 | 19% | 23% |
| 10 or more | 159,945 | 23% | 27% |

## A note on the test

The closed weeks were calculated more than once. The first two runs gave 32.1 and 32.7, because the
database returned equal values in a changing order. That is fixed, and two runs now give identical
files. No choice was changed after the weeks were opened.

## Before real use

Use real due dates and payment terms instead of learned habits, test on another year, and let a
purchasing team record which warnings were useful.
