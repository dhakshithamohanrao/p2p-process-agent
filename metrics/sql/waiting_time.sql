-- Waiting time: days between two milestones, one value per item.
-- An item counts only if both milestones happened exactly once, so nothing has to be matched.
WITH picked AS (
    SELECT
        bad_date,
        CASE $start WHEN 'created' THEN created WHEN 'vendor_invoice' THEN vendor_invoice
            WHEN 'receipt' THEN receipt WHEN 'invoice' THEN invoice END AS t0,
        CASE $end WHEN 'receipt' THEN receipt WHEN 'invoice' THEN invoice
            WHEN 'clearing' THEN clearing END AS t1,
        CASE $start WHEN 'receipt' THEN n_receipts WHEN 'invoice' THEN n_invoices ELSE 1 END AS n0,
        CASE $end WHEN 'receipt' THEN n_receipts WHEN 'invoice' THEN n_invoices
            WHEN 'clearing' THEN n_clearings END AS n1
    FROM scope
),
reached AS (
    SELECT *, (epoch(t1) - epoch(t0)) / 86400 AS days,
        NOT bad_date AND n0 = 1 AND n1 = 1 AS usable
    FROM picked
    WHERE t0 IS NOT NULL AND t1 IS NOT NULL
)
SELECT
    median(days) FILTER (usable) AS median_days,
    quantile_cont(days, 0.9) FILTER (usable) AS p90_days,
    avg(days) FILTER (usable) AS mean_days,
    count(*) FILTER (usable) AS n_items,
    count(*) FILTER (usable AND days < 0) AS n_negative,
    count(*) FILTER (NOT usable) AS n_left_out
FROM reached
