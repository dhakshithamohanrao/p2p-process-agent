-- The items behind a comparison of two groups: one waiting time per item, plus vendor and month.
-- The month is the month of the starting step, so both groups had the same time to finish.
WITH picked AS (
    SELECT
        vendor, bad_date,
        CASE $factor
            WHEN 'payment_block' THEN blocked
            WHEN 'price_or_quantity_change' THEN n_changes > 0
            WHEN 'cancellation' THEN n_cancellations > 0
            WHEN 'several_receipts' THEN n_receipts > 1
        END AS in_group,
        CASE $start WHEN 'created' THEN created WHEN 'vendor_invoice' THEN vendor_invoice
            WHEN 'receipt' THEN receipt WHEN 'invoice' THEN invoice END AS t0,
        CASE $end WHEN 'receipt' THEN receipt WHEN 'invoice' THEN invoice
            WHEN 'clearing' THEN clearing END AS t1,
        CASE $start WHEN 'receipt' THEN n_receipts WHEN 'invoice' THEN n_invoices ELSE 1 END AS n0,
        CASE $end WHEN 'receipt' THEN n_receipts WHEN 'invoice' THEN n_invoices
            WHEN 'clearing' THEN n_clearings END AS n1
    FROM scope
)
SELECT
    in_group, vendor, date_trunc('month', t0)::DATE AS month,
    (epoch(t1) - epoch(t0)) / 86400 AS days
FROM picked
WHERE t0 IS NOT NULL AND t1 IS NOT NULL AND NOT bad_date AND n0 = 1 AND n1 = 1
