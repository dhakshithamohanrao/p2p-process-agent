# Proposal: find out which invoices are really late, then act on those

*For the head of purchasing and the head of accounts payable. [Deutsche Fassung](proposal_de.md)*

## Recommendation

1. **Add the real payment terms and due dates to the data.** Nobody can say today which invoices are late.
2. **Try the Monday list for eight weeks.** It names 50 open invoices to check.
3. **Do not add a second payment run just to be faster.** It would save less than two days.

## Problem

Half of all invoices take more than 45 days from booking to clearing (May and June 2018). It is not known
how many of them are too late, because the system data holds no due dates.

## Evidence

- The vendor explains about 66% of the differences in waiting time. This points to agreed terms and
  habits, not to slow work.
- Invoices with a payment block clear 8.8 days later. Compared with invoices of the same vendor and
  month, it is 3.4 days, with an interval from 0.7 to 6.8. Blocks matter less than they seem.
- About 75% of clearings are booked on a Thursday.

| Possible change | Simulated saving per item |
|---|---:|
| Second payment run each week | 1.6 to 1.7 days |
| Release payment blocks within two days | 1.0 to 2.9 days, an upper guess |
| Both | 2.7 to 4.6 days |

## The change

**Weeks 1 to 2:** export payment terms and due dates, and join them to the open invoices.
**Weeks 3 to 10:** every Monday, one person checks the 50 invoices on the list and notes for each one:
useful, not useful, or already known.

In a test on 19 past weeks, 27 of the 50 invoices on the list really got stuck, against 14 in a random
list. Machine learning was not clearly better, so the list uses a simple rule: closest deadline first.

## Risks

- About 23 of 50 warnings are wrong. If this costs more time than it saves, stop.
- Paying earlier is not always better, because it moves money out sooner.
- The list is about invoices. It must not be used to judge employees. Involve the works council first.
- All results come from one company and one year, 2018.

## How to measure success

| Measure | Now | Target |
|---|---|---|
| Invoices with a known due date | none in the data | at least 95% after week 2 |
| Warnings marked useful | not measured | at least 25 of 50 |
| Invoices past their real due date | not known | first measured in week 2, then lower by week 10 |

Compare vendors on the list with similar vendors that are not on it. Without this, a quiet month would
look like a success.

**Decision needed:** may purchasing use the payment terms, and who checks the list on Mondays?

*Waiting times and shares are counted per order item, because the log has no invoice numbers. No savings in euros are given, because the money values in the data are disguised.*
