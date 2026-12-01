-- Recall broken out by typology, so a rule that catches structuring but misses
-- scam victims doesn't hide behind a good overall number.
SELECT
    c.typology,
    COUNT(*)                                                        AS confirmed_cases,
    SUM(CASE WHEN a.customer_id IS NOT NULL THEN 1 ELSE 0 END)      AS caught
FROM confirmed_cases c
LEFT JOIN (SELECT DISTINCT customer_id FROM alerts) a USING (customer_id)
GROUP BY c.typology
ORDER BY c.typology
