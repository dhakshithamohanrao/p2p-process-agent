-- Clearing weekday: on which day invoices are cleared, counted as actions, not as items.
SELECT
    isodow(e.time_local) AS weekday,
    count(*) AS n_events,
    count(DISTINCT (e.order_id, e.time_local, e.user_id)) AS n_actions,
    count(*) / sum(count(*)) OVER () AS share_events
FROM events AS e
JOIN scope USING (item_id)
WHERE e.activity = 'Clear Invoice'
GROUP BY weekday
ORDER BY weekday
