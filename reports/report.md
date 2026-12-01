# Alert threshold tuning report

Tested 23 thresholds ($3,000 to $25,000) across 5 look-back windows (1, 3, 7, 14, 30 days), 115 rules in all, against 259 confirmed cases.

## Recommendation

**$15,000 in 14 days.** It's the rule with the fewest alerts that still catches at least 90% of confirmed cases.

| | Current rule | Recommended |
|---|---|---|
| Rule | $10,000 in 1 day | $15,000 in 14 days |
| Confirmed cases caught | 28 of 259 (10.8%) | 236 of 259 (91.1%) |
| Alerts per month | 23.3 | 185.5 |
| Analyst hours per month | 7.8 | 61.8 |
| Precision | 21.1% | 35.6% |

## Recall by typology

| Typology | Cases | Current rule | Recommended |
|---|---|---|---|
| Mule | 76 | 0 (0%) | 76 (100%) |
| Scam victim | 116 | 17 (15%) | 93 (80%) |
| Structurer | 67 | 11 (16%) | 67 (100%) |

Recall for scam victim is under the 90% target. A separate rule built for that pattern is usually a better fix than lowering the threshold for everyone.

## Above- and below-the-line testing

Samples of up to 40 customers from 20% above and 20% below $15,000, reviewed for whether the activity was truly suspicious.

| Band | Customers in band | Sampled | Productive | Productive rate |
|---|---|---|---|---|
| Above the line ($15,000 to $18,000) | 165 | 40 | 3 | 8% |
| Below the line ($12,000 to $15,000) | 114 | 40 | 5 | 12% |

The below-the-line sample is still fairly productive, so a lower threshold is worth testing.

## Best rule for each window

The lowest-alert rule in each window that meets 90% recall.

| Window | Threshold | Recall | Alerts per month | Precision |
|---|---|---|---|---|
| 1 day | $4,000 | 91.1% | 660.0 | 26.9% |
| 3 days | $6,000 | 97.3% | 446.9 | 28.4% |
| 7 days | $11,000 | 91.5% | 212.1 | 32.0% |
| 14 days | $15,000 | 91.1% | 185.5 | 35.6% |
| 30 days | $15,000 | 91.1% | 260.2 | 32.1% |

![Recall vs. workload](recall_vs_alerts.png)

Full grid: [`threshold_grid.csv`](threshold_grid.csv)
