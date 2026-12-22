-- Variants: the distinct paths items take, most common first.
WITH paths AS (
    SELECT e.item_id, string_agg(e.activity, ' > ' ORDER BY e.position) AS path
    FROM events AS e
    JOIN scope USING (item_id)
    GROUP BY e.item_id
)
SELECT
    path,
    count(*) AS n_items,
    count(*) / sum(count(*)) OVER () AS share,
    count(*) OVER () AS n_variants
FROM paths
GROUP BY path
ORDER BY n_items DESC, path
LIMIT $top
