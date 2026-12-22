-- The items a question is about. Every metric starts here, so filters always mean the same thing.
SELECT i.*, m.* EXCLUDE (item_id), date_trunc('month', m.created)::DATE AS created_month
FROM items AS i
JOIN milestones AS m USING (item_id)
WHERE ($category IS NULL OR i.category_code = $category)
  AND ($spend_area IS NULL OR i.spend_area = $spend_area)
  AND ($vendor IS NULL OR i.vendor = $vendor)
  AND ($company IS NULL OR i.company = $company)
  AND ($month_from IS NULL OR m.created >= $month_from::DATE)
  AND ($month_to IS NULL OR m.created < $month_to::DATE + INTERVAL 1 MONTH)
