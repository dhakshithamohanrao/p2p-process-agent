# 001: What this data cannot answer

**Status:** accepted

The BPI Challenge 2019 log records steps on purchase order items. It does not record everything a
purchasing manager will ask about. The agent must refuse, or state an assumption, in these cases.

| Question | Why the data is not enough | What the agent does |
|---|---|---|
| Was this invoice late? | There are no due dates or payment terms. | Names the payment term it assumed. |
| Was the vendor paid? | "Clear Invoice" is an accounting step, not a bank transfer. | Says "cleared", never "paid". |
| Which approver causes delays? | "Release Purchase Order" appears on very few items. | Refuses and explains. |
| How many euros would we save? | Money values are disguised. | Refuses. Offers shares and rankings. |
| Which clearing belongs to which invoice? | There are no invoice numbers. | Uses one value per item and labels it. |
| Who is the slowest employee? | It would monitor individual people. | Always refuses. |

## Consequences

- Items with a problem are flagged in `milestones`, never deleted, so each metric states what it
  leaves out.
- Every waiting time has one value per item. No metric joins all invoices with all clearings.
- The log ends before young orders can finish, so completion is reported by the month of creation.
- All times are stored in UTC and on the Dutch clock. Vendor invoices always show 23:59 Dutch time,
  so they are dates, not real times.
