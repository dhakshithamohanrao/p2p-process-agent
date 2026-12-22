-- The four tables every metric is allowed to use. Problem items are flagged, never deleted.

CREATE OR REPLACE TABLE events AS
SELECT
    row_number() OVER (ORDER BY filename, file_row_number) AS event_id,
    item_id,
    split_part(item_id, '_', 1) AS order_id,
    position::INTEGER AS position,
    activity,
    time_utc::TIMESTAMP AS time_utc,
    time_local::TIMESTAMP AS time_local,
    "user" AS user_id,
    CASE
        WHEN "user" = 'NONE' THEN 'unknown'
        WHEN starts_with("user", 'batch_') THEN 'batch'
        ELSE 'human'
    END AS user_kind,
    net_worth
FROM read_parquet(getvariable('event_files'), filename = true, file_row_number = true)
ORDER BY event_id;

CREATE OR REPLACE TABLE items AS
SELECT
    item_id, order_id, item_no, vendor, vendor_name, company, category,
    CASE category
        WHEN '3-way match, invoice before GR' THEN '3way_before'
        WHEN '3-way match, invoice after GR' THEN '3way_after'
        WHEN '2-way match' THEN '2way'
        WHEN 'Consignment' THEN 'consignment'
    END AS category_code,
    item_type, document_type, document_category,
    spend_area, sub_spend_area, spend_class, source,
    gr_based_invoice, goods_receipt
FROM read_parquet(getvariable('item_files'))
ORDER BY item_id;

-- One row per item, so no metric ever needs to join events with events.
CREATE OR REPLACE TABLE milestones AS
WITH m AS (
    SELECT
        item_id,
        count(*) AS n_events,
        min(time_local) AS first_event,
        max(time_local) AS last_event,
        min(time_local) FILTER (activity = 'Create Purchase Order Item') AS created,
        min(time_local) FILTER (activity = 'Vendor creates invoice') AS vendor_invoice,
        min(time_local) FILTER (activity = 'Record Goods Receipt') AS receipt,
        min(time_local) FILTER (activity = 'Record Invoice Receipt') AS invoice,
        min(time_local) FILTER (activity = 'Clear Invoice') AS clearing,
        max(time_local) FILTER (activity = 'Clear Invoice') AS last_clearing,
        min(time_local) FILTER (activity = 'Remove Payment Block') AS block_removed,
        count(*) FILTER (activity = 'Record Goods Receipt') AS n_receipts,
        count(*) FILTER (activity = 'Record Invoice Receipt') AS n_invoices,
        count(*) FILTER (activity = 'Clear Invoice') AS n_clearings,
        count(*) FILTER (activity IN ('Set Payment Block', 'Remove Payment Block')) AS n_blocks,
        count(*) FILTER (activity IN ('Change Price', 'Change Quantity')) AS n_changes,
        count(*) FILTER (
            activity IN ('Cancel Goods Receipt', 'Cancel Invoice Receipt',
                         'Cancel Subsequent Invoice')
        ) AS n_cancellations,
        count(*) FILTER (activity = 'Delete Purchase Order Item') AS n_deletions,
        count(*) FILTER (activity = 'Reactivate Purchase Order Item') AS n_reactivations,
        bool_or(year(time_local) NOT IN (2018, 2019)) AS bad_date
    FROM events
    GROUP BY item_id
)
SELECT
    m.*,
    n_blocks > 0 AS blocked,
    n_deletions > 0 OR n_cancellations > 0 AS cancelled,
    n_clearings = 0 AS unfinished,
    n_receipts = 1 AND n_invoices = 1 AND n_clearings = 1 AS one_of_each,
    (epoch(invoice) - epoch(receipt)) / 86400 AS receipt_to_invoice_days,
    (epoch(clearing) - epoch(invoice)) / 86400 AS invoice_to_clearing_days,
    (epoch(clearing) - epoch(vendor_invoice)) / 86400 AS vendor_invoice_to_clearing_days
FROM m
ORDER BY item_id;

-- One click by one person can write the same event on hundreds of items. Count it once.
CREATE OR REPLACE TABLE actions AS
SELECT
    order_id, activity, time_local, user_id, any_value(user_kind) AS user_kind,
    count(DISTINCT item_id) AS n_items,
    count(*) AS n_events
FROM events
GROUP BY order_id, activity, time_local, user_id
ORDER BY order_id, time_local, activity, user_id;
