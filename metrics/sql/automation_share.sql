-- Automation share: actions by batch users divided by all actions with a known user.
-- Activities with fewer than five human users are hidden, so nobody can be singled out.
WITH a AS (
    SELECT DISTINCT e.order_id, e.activity, e.time_local, e.user_id, e.user_kind
    FROM events AS e
    JOIN scope USING (item_id)
    WHERE e.user_kind <> 'unknown'
)
SELECT
    activity,
    count(*) AS n_actions,
    count(*) FILTER (user_kind = 'batch') / count(*) AS share_automated
FROM a
GROUP BY activity
HAVING count(DISTINCT user_id) FILTER (user_kind = 'human') NOT BETWEEN 1 AND 4
ORDER BY n_actions DESC, activity
