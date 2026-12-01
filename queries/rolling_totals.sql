-- Rolling cash-in total for each customer at each deposit.
-- :days is the look-back window. A 14-day window sums every deposit from the
-- 14 days up to and including this one.
SELECT
    customer_id,
    txn_id,
    txn_time,
    amount_usd,
    SUM(amount_usd) OVER (
        PARTITION BY customer_id
        ORDER BY julianday(txn_time)
        RANGE BETWEEN :days PRECEDING AND CURRENT ROW
    ) AS rolling_total
FROM transactions
