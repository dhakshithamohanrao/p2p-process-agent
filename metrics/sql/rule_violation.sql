-- Rule violation: cleared before any goods receipt, where a receipt is required.
-- 2-way and consignment items need no match with a receipt, so they are never counted.
SELECT
    count(*) AS n_items,
    count(*) FILTER (receipt IS NULL OR receipt > clearing) AS n_violations,
    count(*) FILTER (receipt IS NULL OR receipt > clearing)
        / nullif(count(*), 0) AS share_violations,
    list(item_id ORDER BY item_id)
        FILTER (receipt IS NULL OR receipt > clearing)[1:5] AS examples
FROM scope
WHERE category_code IN ('3way_before', '3way_after') AND goods_receipt AND clearing IS NOT NULL
  AND NOT bad_date
