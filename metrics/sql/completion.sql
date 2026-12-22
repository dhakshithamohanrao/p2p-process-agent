-- Completion: share of items that reached clearing, by the month the item was created.
-- Young orders have had less time, so one overall share would read them as failures.
SELECT
    strftime(created_month, '%Y-%m') AS month,
    count(*) AS n_items,
    count(clearing) AS n_cleared,
    count(clearing) / count(*) AS share_cleared
FROM scope
WHERE NOT bad_date AND created IS NOT NULL
GROUP BY created_month
ORDER BY created_month
