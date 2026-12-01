import csv
import tempfile
import unittest
from pathlib import Path

from tuning import tune


def write_data(folder: Path, txns: list, cases: list) -> None:
    with open(folder / "transactions.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["txn_id", "customer_id", "txn_time", "amount_usd"])
        w.writeheader()
        for i, (cid, when, amt) in enumerate(txns):
            w.writerow({"txn_id": f"T{i}", "customer_id": cid, "txn_time": when, "amount_usd": amt})
    with open(folder / "confirmed_cases.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["customer_id", "typology", "outcome"])
        w.writeheader()
        for cid, typ in cases:
            w.writerow({"customer_id": cid, "typology": typ, "outcome": "SAR filed"})


class TuningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        write_data(self.dir, [
            # A: three $4,000 deposits over 10 days -> $12,000 in 14 days, under $10,000 in any 1 day
            ("A", "2026-06-01 10:00:00", 4000), ("A", "2026-06-05 10:00:00", 4000),
            ("A", "2026-06-10 10:00:00", 4000),
            # B: one $11,000 deposit (not a confirmed case)
            ("B", "2026-06-02 12:00:00", 11000),
            # C: small deposits far apart, never near any threshold
            ("C", "2026-06-01 09:00:00", 500), ("C", "2026-08-01 09:00:00", 500),
            # D: $6,000 twice, 20 days apart -> never $12,000 inside 14 days
            ("D", "2026-06-01 09:00:00", 6000), ("D", "2026-06-21 09:00:00", 6000),
        ], [("A", "structurer"), ("D", "mule")])
        self.db = tune.load(self.dir)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_rolling_window_sums_inside_the_window_only(self):
        r = tune.evaluate(self.db, 12000, 14)
        self.assertEqual(r["confirmed_caught"], 1)          # A, not D
        self.assertEqual(r["alerted_customers"], 1)

    def test_single_day_rule_misses_split_deposits(self):
        r = tune.evaluate(self.db, 10000, 1)
        self.assertEqual(r["confirmed_caught"], 0)           # A never hits $10K in one day
        self.assertEqual(r["alerted_customers"], 1)          # B does
        self.assertEqual(r["precision"], 0.0)

    def test_recall_and_precision(self):
        r = tune.evaluate(self.db, 6000, 30)
        self.assertEqual(r["confirmed_cases"], 2)
        self.assertEqual(r["confirmed_caught"], 2)           # A and D
        self.assertAlmostEqual(r["recall"], 1.0)
        self.assertAlmostEqual(r["precision"], 2 / 3, places=3)  # A, D, and B alerted

    def test_suppression_keeps_one_alert_per_window(self):
        rows = [("A", "t1", "", 0.0, 1), ("A", "t2", "", 3.0, 1), ("A", "t3", "", 15.0, 1),
                ("B", "t4", "", 1.0, 1)]
        kept = tune.suppress(rows, 14)
        self.assertEqual([k[1] for k in kept], ["t1", "t3", "t4"])

    def test_recommend_picks_fewest_alerts_meeting_target(self):
        grid = [
            {"threshold": 5000, "window_days": 7, "alerts": 90, "recall": 0.95, "precision": 0.2},
            {"threshold": 9000, "window_days": 14, "alerts": 40, "recall": 0.91, "precision": 0.4},
            {"threshold": 20000, "window_days": 30, "alerts": 10, "recall": 0.60, "precision": 0.7},
        ]
        self.assertEqual(tune.recommend(grid, 0.90)["threshold"], 9000)
        self.assertIsNone(tune.recommend(grid, 0.99))

    def test_line_samples_split_above_and_below(self):
        s = tune.line_samples(self.db, 12000, 14)
        self.assertEqual(s["ATL"]["population"], 1)          # A at exactly $12,000
        self.assertEqual(s["ATL"]["productive"], 1)
        self.assertEqual(s["BTL"]["population"], 1)          # B at $11,000

    def test_full_run_writes_reports(self):
        out = self.dir / "reports"
        result = tune.run(0.5, self.dir, out)
        self.assertIsNotNone(result["recommended"])
        for name in ("report.md", "threshold_grid.csv"):
            self.assertTrue((out / name).exists())
        self.assertIn("Recommendation", (out / "report.md").read_text())


if __name__ == "__main__":
    unittest.main()
