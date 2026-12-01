-- Every deposit where the customer's rolling total is at or over the threshold.
-- tune.py then keeps one alert per customer per window: after an alert, that
-- customer won't alert again until the window has passed, the same suppression
-- most monitoring systems use so analysts aren't flooded with repeats.
WITH rolling AS (
    SELECT
        customer_id,
        txn_id,
        txn_time,
        julianday(txn_time) AS day_number,
        SUM(amount_usd) OVER (
            PARTITION BY customer_id
            ORDER BY julianday(txn_time)
            RANGE BETWEEN :days PRECEDING AND CURRENT ROW
        ) AS rolling_total
    FROM transactions
)
SELECT customer_id, txn_id, txn_time, day_number, ROUND(rolling_total, 2) AS rolling_total
FROM rolling
WHERE rolling_total >= :threshold
ORDER BY customer_id, day_number
