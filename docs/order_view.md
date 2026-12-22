# Orders instead of items

The log has one row per order item. One click that books an invoice for 40 items appears as 40
events. 37.0% of the 76,349 orders have more than one item, and the largest has 429.

`python -m mining.order_view` writes the log in the
[OCEL 2.0](https://www.ocel-standard.org/) format, in which one event can touch several objects:
an order, its vendor and its items. User IDs are left out.

## A finding that changes

**Rework looks almost twice as common when you count orders.** A price or quantity change hits
10.5% of the items, but 18.4% of the orders. Payment blocks show no such difference.

| | Share of items | Share of orders | Share of orders with one item |
|---|---:|---:|---:|
| Payment block released | 22.2% | 21.8% | 17.5% |
| Price or quantity changed | 10.5% | 18.4% | 12.6% |
| Something cancelled or deleted | 6.8% | 11.0% | 7.6% |

Part of this is simple: an order with many items has more chances to be hit once. The last column
shows it, because orders with one item have fewer changes. Say which one you count. For the work of
a purchasing team, the order is the better unit.

## Work is not the number of events

| Step | Events | Actions | Items per action |
|---|---:|---:|---:|
| Record Goods Receipt | 314,097 | 149,836 | 2.1 |
| Create Purchase Order Item | 251,734 | 80,245 | 3.1 |
| Record Invoice Receipt | 228,760 | 104,911 | 2.2 |
| Vendor creates invoice | 219,919 | 82,696 | 2.7 |
| Clear Invoice | 194,393 | 63,416 | 3.1 |
| Record Service Entry Sheet | 164,975 | 27,544 | 6.0 |
| Remove Payment Block | 57,136 | 19,578 | 2.9 |

Service entry sheets look like one of the largest jobs. Six items are recorded per action, so the
number of actions is much smaller. An action is the same step on the same order at the same minute by
the same user.

## Compared with the published version

[Khayatbashi, Hartig and Jalali](https://doi.org/10.4121/46a7e15b-10c7-4ab2-988d-ee67d8ea515a.v1) published this log
in the older OCEL 1.0 format in 2023 (CC BY 4.0).

| | Published | Here |
|---|---:|---:|
| Items | 251,734 | 251,734 |
| Orders | 76,349 | 76,349 |
| Vendors | 1,975 | 1,975 |
| Users | 627 | left out |
| Events | 1,595,923, one per item | 615,637, one per action |

Before merging, both have the same number of events for every step.
