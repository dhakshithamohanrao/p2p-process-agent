-- Assumed lateness: cleared later than the vendor's invoice date plus an assumed payment term.
-- An open item whose assumed due date is after the end of the log is undecided, never late.
WITH due AS (
    SELECT clearing, vendor_invoice + to_days($term_days::INTEGER) AS due_date
    FROM scope
    WHERE vendor_invoice IS NOT NULL AND NOT bad_date
),
judged AS (
    SELECT CASE
        WHEN clearing IS NOT NULL THEN clearing > due_date
        WHEN due_date < $log_end::TIMESTAMP THEN true
    END AS late
    FROM due
)
SELECT
    count(late) AS n_items,
    count(*) FILTER (late) AS n_late,
    count(*) FILTER (late) / nullif(count(late), 0) AS share_late,
    count(*) - count(late) AS n_undecided
FROM judged
