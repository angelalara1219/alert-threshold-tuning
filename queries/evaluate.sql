-- How a rule performed, at the customer level.
-- Recall: share of confirmed cases the rule alerted on.
-- Precision: share of alerted customers who turned out to be confirmed cases.
SELECT
    (SELECT COUNT(*) FROM alerts)                                   AS alerts,
    (SELECT COUNT(DISTINCT customer_id) FROM alerts)                AS alerted_customers,
    (SELECT COUNT(*) FROM confirmed_cases)                          AS confirmed_cases,
    (SELECT COUNT(DISTINCT a.customer_id)
       FROM alerts a JOIN confirmed_cases c USING (customer_id))    AS confirmed_caught
