# 003: What "stuck" means, and choices made before the closed weeks

**Status:** accepted. Written and pushed before the weeks from 3 September 2018 were opened.

## Definition

An invoice is **stuck** if it is not cleared 14 days after the date on which this vendor's invoices
usually clear. The usual date is the vendor's invoice date plus the median time its earlier invoices
took. If that date has already passed at booking, the 14 days start at booking. A vendor with fewer
than 5 cleared invoices gets the median of all vendors.

The log has no invoice numbers. Items of one order whose first invoice was booked at the same minute
count as one invoice.

## Why not "longer than 60 days"

The project's first test used that definition and was right for 98% of the riskiest tenth. It mostly
learned which vendors have long payment terms. Nothing is wrong with those invoices.

## Four traps found while building this

| Trap | What it looked like | What we do |
|---|---|---|
| Early months | 89% of the invoices booked in February looked stuck, because a vendor's habit could only be learned from its fastest clearings. | Results count for invoices booked from May on. |
| Warnings that come too late | LightGBM was right for 49.8 of 50, mostly one or two days before the deadline. | A warning must come at least 7 days before the deadline, so one payment run is left. |
| One vendor fills the list | All 50 top warnings came from a single vendor. | At most 5 invoices per vendor, for every method. |
| Results the log cannot show | Late in the year, many deadlines lie after the end of the log. | Such rows are not scored. The rule uses only the deadline, never the result. |

## Fixed before the closed weeks are opened

- **Method:** LightGBM with the settings in `early_warning/model.py`, trained again every Monday on
  all results known by then.
- **Why:** on the tuning weeks (16 July to 13 August) it was right for 39.4 of 50 warnings. Logistic
  regression reached 35.4, "closest deadline first" 34.2, the highest value 27.8, a random list 22.0
  and the vendor's past late rate 20.4.
- **Main measure:** how many of the 50 invoices on Monday's list really get stuck, as an average over
  all closed weeks.
- **Compared with** the vendor's past late rate, as planned, and with "closest deadline first", which
  is the stronger simple rule.
- **Interval:** 95%, resampling blocks of three neighbouring weeks.
- **If the model does not clearly beat the stronger rule,** the product uses the rule.
- User IDs are never used.
