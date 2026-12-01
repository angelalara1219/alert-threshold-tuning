# Alert Threshold Tuning

A SQL-based method for answering one of the most common questions in transaction monitoring: **where should this alert rule sit?** It tests a grid of dollar thresholds and look-back windows against confirmed cases, recommends a rule, and runs above-the-line and below-the-line testing before anyone signs off.

**All data in this repo is synthetic.** The customers, deposits, and cases are made up.

## Why I built this

I've done this analysis for real. Using SQL and Power BI, I tested where an alert rule should sit by comparing dollar thresholds and look-back windows against confirmed cases.

Thresholds are easy to set by gut feel and hard to defend that way. Too low and analysts drown in alerts. Too high and real cases slip through. The only way to settle it is to test it, show the trade-off, and write down why you picked the rule you did. This project is a public rebuild of that method on synthetic data, so the numbers here are different from the real analysis.

— Angela Lara, CAMS

## How it works

```
data/transactions.csv ──┐
                        ├─> SQLite ─> queries/alerts.sql ──> suppression ─> queries/evaluate.sql ─> 115-rule grid
data/confirmed_cases.csv┘              (rolling totals)      (1 per window)  (recall, precision)        │
                                                                                                        ▼
                                              reports/report.md  <──  ATL / BTL samples  <──  recommended rule
```

1. **Load** six months of synthetic cash deposits at crypto kiosks (30,064 deposits, 3,000 customers) and 259 confirmed cases into SQLite.
2. **Compute rolling totals in SQL.** A window function sums each customer's deposits over the look-back period at every deposit ([`queries/alerts.sql`](queries/alerts.sql)).
3. **Generate alerts** wherever the rolling total reaches the threshold, keeping one alert per customer per window so the same customer doesn't alert on every deposit.
4. **Score each rule** against confirmed cases ([`queries/evaluate.sql`](queries/evaluate.sql)): recall, precision, alerts per month, and analyst hours.
5. **Recommend** the rule with the fewest alerts that still meets the recall target (90% by default).
6. **Check recall by typology** ([`queries/recall_by_typology.sql`](queries/recall_by_typology.sql)), so a rule that catches structuring but misses scam victims can't hide behind a good overall number.
7. **Run above-the-line and below-the-line testing** ([`queries/peak_totals.sql`](queries/peak_totals.sql)) on samples just over and just under the recommended threshold.

## The synthetic data

| Profile | What it looks like |
|---|---|
| Ordinary customers | A few deposits a month, with the occasional honest big week (a bonus, a tax refund, a car sale) |
| Heavy legitimate users | Frequent deposits that add up, with nothing suspicious behind them |
| Scam victims | Deposits that climb over one to three weeks as a scammer pushes for more |
| Structurers | Each deposit kept under $10,000, but they keep coming back |
| Money mules | Frequent mid-size deposits on someone else's behalf |

The legitimate noise is on purpose. Without it, any rule looks great.

## Results from the sample run

Tested 23 thresholds ($3,000 to $25,000) across 5 windows (1, 3, 7, 14, and 30 days): 115 rules in all.

### Recommendation: $15,000 in 14 days

| | Current rule | Recommended |
|---|---|---|
| Rule | $10,000 in 1 day | $15,000 in 14 days |
| Confirmed cases caught | 28 of 259 (10.8%) | **236 of 259 (91.1%)** |
| Alerts per month | 23.3 | 185.5 |
| Analyst hours per month (20 min/alert) | 7.8 | 61.8 |
| Precision | 21.1% | **35.6%** |

The current single-day rule is cheap because it barely catches anything. Patterns that spread deposits over days or weeks walk right past it.

![Recall vs. workload](reports/recall_vs_alerts.png)

The 14-day window gets to 90% recall with the least work. Short windows need low thresholds to catch spread-out activity, which floods the queue. Very long windows start sweeping in heavy legitimate users.

### Recall by typology

| Typology | Cases | Current rule | Recommended |
|---|---|---|---|
| Mule | 76 | 0 (0%) | 76 (100%) |
| Scam victim | 116 | 17 (15%) | 93 (80%) |
| Structurer | 67 | 11 (16%) | 67 (100%) |

Scam victims fall short of the 90% target even though the overall number clears it. The report flags this automatically. A separate rule built for escalating deposits is a better fix than dropping the threshold for everyone.

### Above- and below-the-line testing

| Band | Customers in band | Sampled | Productive | Productive rate |
|---|---|---|---|---|
| Above the line ($15,000 to $18,000) | 165 | 40 | 3 | 8% |
| Below the line ($12,000 to $15,000) | 114 | 40 | 5 | 12% |

The below-the-line sample turned up about as much real activity as the above-the-line sample, so the report says a lower threshold is worth testing before this rule goes live. That's the point of BTL testing: it can push back on a recommendation that looks good on paper.

The full report is in [`reports/report.md`](reports/report.md), and every rule's numbers are in [`reports/threshold_grid.csv`](reports/threshold_grid.csv).

## Run it yourself

```bash
pip install -r requirements.txt      # matplotlib, for the chart
python -m tuning.generate            # writes data/transactions.csv and data/confirmed_cases.csv
python -m tuning.tune                # writes reports/
python -m tuning.tune --target-recall 0.85
python -m unittest discover -s tests
```

## Design choices

- **The SQL does the heavy lifting.** Rolling totals, the case join, and the typology breakout are all plain SQL with window functions, so the logic can move into a production database as is.
- **Customer-level scoring.** A confirmed case counts as caught if the customer alerted at all during the period. That's how most teams measure whether a rule is doing its job.
- **One alert per customer per window**, which matches how most monitoring systems suppress repeats.
- **Workload is part of the answer.** Every rule shows alerts and analyst hours per month, because a rule your team can't work isn't a real option.

## Notes

- Synthetic data only. Nothing here comes from any employer or real customer.
- In real life, ATL and BTL samples are reviewed by analysts. Here the synthetic case labels stand in for that review.
- This is a portfolio project, not legal advice.

## Related projects

- [EDD Customer Risk Scoring](https://github.com/angelalara1219/edd-customer-risk-scoring)
- [CTR and GTO Monitor](https://github.com/angelalara1219/ctr-gto-monitor)

## License

MIT
