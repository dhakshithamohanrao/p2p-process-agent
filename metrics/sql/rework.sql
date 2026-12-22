-- Rework: price or quantity changes, cancellations and reactivations.
-- Repeated goods receipts are shown but are not rework: partial deliveries are normal.
SELECT
    count(*) AS n_items,
    count(*) FILTER (n_changes + n_cancellations + n_reactivations > 0) AS n_rework,
    count(*) FILTER (n_changes + n_cancellations + n_reactivations > 0)
        / nullif(count(*), 0) AS share_rework,
    count(*) FILTER (n_changes > 0) AS n_changed,
    count(*) FILTER (n_cancellations > 0) AS n_cancelled,
    count(*) FILTER (n_reactivations > 0) AS n_reactivated,
    count(*) FILTER (n_receipts > 1) AS n_repeated_receipts
FROM scope
