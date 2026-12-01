-- Each customer's highest rolling total in the period, and whether they're a
-- confirmed case. Used to pull above-the-line and below-the-line samples.
WITH rolling AS (
    SELECT
        customer_id,
        SUM(amount_usd) OVER (
            PARTITION BY customer_id
            ORDER BY julianday(txn_time)
            RANGE BETWEEN :days PRECEDING AND CURRENT ROW
        ) AS rolling_total
    FROM transactions
)
SELECT
    r.customer_id,
    ROUND(MAX(r.rolling_total), 2)                                  AS peak_total,
    CASE WHEN c.customer_id IS NULL THEN 0 ELSE 1 END              AS confirmed
FROM rolling r
LEFT JOIN confirmed_cases c USING (customer_id)
GROUP BY r.customer_id
