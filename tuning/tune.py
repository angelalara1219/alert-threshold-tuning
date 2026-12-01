"""Test a grid of alert thresholds and look-back windows, then recommend one.

For every combination of dollar threshold and window, the SQL in queries/ generates alerts and
scores them against confirmed cases. The recommended rule is the one that meets the recall
target with the fewest alerts. Then it pulls above-the-line and below-the-line samples around
that threshold, the way a tuning review would before anyone signs off on a change.

Usage:
    python -m tuning.tune
    python -m tuning.tune --target-recall 0.85
"""

import argparse
import csv
import random
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
QUERIES = ROOT / "queries"
REPORTS = ROOT / "reports"

THRESHOLDS = list(range(3000, 25001, 1000))
WINDOWS = [1, 3, 7, 14, 30]
CURRENT_RULE = (10000, 1)      # baseline: $10,000 in one day
MINUTES_PER_ALERT = 20
MONTHS = 184 / 30.4             # the synthetic data covers May through October
SAMPLE_SIZE = 40
BAND = 0.20                     # samples come from 20% above and below the line


def sql(name: str) -> str:
    return (QUERIES / f"{name}.sql").read_text(encoding="utf-8")


def load(data_dir: Path = DATA) -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE transactions (txn_id TEXT, customer_id TEXT, txn_time TEXT, amount_usd REAL)")
    db.execute("CREATE TABLE confirmed_cases (customer_id TEXT, typology TEXT, outcome TEXT)")
    with open(data_dir / "transactions.csv", newline="", encoding="utf-8") as f:
        db.executemany("INSERT INTO transactions VALUES (:txn_id, :customer_id, :txn_time, :amount_usd)",
                       csv.DictReader(f))
    with open(data_dir / "confirmed_cases.csv", newline="", encoding="utf-8") as f:
        db.executemany("INSERT INTO confirmed_cases VALUES (:customer_id, :typology, :outcome)",
                       csv.DictReader(f))
    db.execute("CREATE INDEX ix_txn ON transactions (customer_id, txn_time)")
    return db


def suppress(rows: list, days: int) -> list:
    """Keep one alert per customer per window. Rows come sorted by customer and time."""
    kept, last = [], {}
    for customer_id, txn_id, txn_time, day_number, total in rows:
        if customer_id in last and day_number - last[customer_id] < days:
            continue
        last[customer_id] = day_number
        kept.append((customer_id, txn_id, txn_time, total))
    return kept


def evaluate(db: sqlite3.Connection, threshold: float, days: int) -> dict:
    rows = db.execute(sql("alerts"), {"threshold": threshold, "days": days}).fetchall()
    db.execute("DROP TABLE IF EXISTS alerts")
    db.execute("CREATE TEMP TABLE alerts (customer_id TEXT, txn_id TEXT, txn_time TEXT, rolling_total REAL)")
    db.executemany("INSERT INTO alerts VALUES (?, ?, ?, ?)", suppress(rows, days))
    alerts, alerted, confirmed, caught = db.execute(sql("evaluate")).fetchone()
    return {
        "threshold": threshold,
        "window_days": days,
        "alerts": alerts,
        "alerts_per_month": round(alerts / MONTHS, 1),
        "analyst_hours_per_month": round(alerts / MONTHS * MINUTES_PER_ALERT / 60, 1),
        "alerted_customers": alerted,
        "confirmed_caught": caught,
        "confirmed_cases": confirmed,
        "recall": round(caught / confirmed, 4) if confirmed else 0.0,
        "precision": round(caught / alerted, 4) if alerted else 0.0,
    }


def by_typology(db: sqlite3.Connection, threshold: float, days: int) -> list:
    evaluate(db, threshold, days)
    return db.execute(sql("recall_by_typology")).fetchall()


def recommend(grid: list, target: float) -> dict | None:
    meeting = [g for g in grid if g["recall"] >= target]
    if not meeting:
        return None
    return min(meeting, key=lambda g: (g["alerts"], -g["precision"], g["window_days"]))


def line_samples(db: sqlite3.Connection, threshold: float, days: int, seed: int = 1219) -> dict:
    """Above-the-line (ATL) and below-the-line (BTL) review samples.

    ATL: customers whose peak total landed just over the threshold. Are those alerts worth it?
    BTL: customers whose peak total landed just under it. What would a lower threshold catch?
    In real life an analyst reviews the sample by hand. Here the synthetic outcome stands in for
    that review.
    """
    peaks = db.execute(sql("peak_totals"), {"days": days}).fetchall()
    atl = [p for p in peaks if threshold <= p[1] < threshold * (1 + BAND)]
    btl = [p for p in peaks if threshold * (1 - BAND) <= p[1] < threshold]
    rng = random.Random(seed)
    out = {}
    for name, pop in (("ATL", atl), ("BTL", btl)):
        sample = rng.sample(pop, min(SAMPLE_SIZE, len(pop)))
        productive = sum(p[2] for p in sample)
        out[name] = {"population": len(pop), "sampled": len(sample), "productive": productive,
                     "rate": productive / len(sample) if sample else 0.0}
    return out


def chart(grid: list, rec: dict | None, path: Path) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    fig, ax = plt.subplots(figsize=(8, 4.8))
    for days in WINDOWS:
        pts = sorted((g["alerts_per_month"], g["recall"] * 100) for g in grid if g["window_days"] == days)
        ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", markersize=3, linewidth=1.4,
                label=f"{days}-day window")
    if rec:
        ax.scatter([rec["alerts_per_month"]], [rec["recall"] * 100], s=140, facecolors="none",
                   edgecolors="black", linewidths=1.6, zorder=5)
        ax.annotate(f"Recommended: ${rec['threshold']:,.0f} / {rec['window_days']} days",
                    (rec["alerts_per_month"], rec["recall"] * 100), xytext=(12, -22),
                    textcoords="offset points", fontsize=9)
    ax.set_xlabel("Alerts per month (analyst workload)")
    ax.set_ylabel("Confirmed cases caught (%)")
    ax.set_title("Recall vs. workload for each threshold and window")
    ax.grid(alpha=0.3)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def days_label(days: int) -> str:
    return "1 day" if days == 1 else f"{days} days"


def money(x: float) -> str:
    return f"${x:,.0f}"


def report(grid, rec, current, typ_rec, typ_cur, samples, target) -> str:
    lines = ["# Alert threshold tuning report", "",
             f"Tested {len(THRESHOLDS)} thresholds ({money(THRESHOLDS[0])} to {money(THRESHOLDS[-1])}) "
             f"across {len(WINDOWS)} look-back windows ({', '.join(str(w) for w in WINDOWS)} days), "
             f"{len(grid)} rules in all, against {current['confirmed_cases']} confirmed cases.", ""]
    if not rec:
        return "\n".join(lines + [f"No rule reached the {target:.0%} recall target."]) + "\n"
    lines += ["## Recommendation", "",
              f"**{money(rec['threshold'])} in {days_label(rec['window_days'])}.** It's the rule with the fewest "
              f"alerts that still catches at least {target:.0%} of confirmed cases.", "",
              "| | Current rule | Recommended |", "|---|---|---|",
              f"| Rule | {money(current['threshold'])} in {days_label(current['window_days'])} | "
              f"{money(rec['threshold'])} in {days_label(rec['window_days'])} |",
              f"| Confirmed cases caught | {current['confirmed_caught']} of {current['confirmed_cases']} "
              f"({current['recall']:.1%}) | {rec['confirmed_caught']} of {rec['confirmed_cases']} ({rec['recall']:.1%}) |",
              f"| Alerts per month | {current['alerts_per_month']:,} | {rec['alerts_per_month']:,} |",
              f"| Analyst hours per month | {current['analyst_hours_per_month']:,} | {rec['analyst_hours_per_month']:,} |",
              f"| Precision | {current['precision']:.1%} | {rec['precision']:.1%} |", "",
              "## Recall by typology", "", "| Typology | Cases | Current rule | Recommended |", "|---|---|---|---|"]
    cur = {t: c for t, _, c in typ_cur}
    for t, n, c in typ_rec:
        lines.append(f"| {t.capitalize()} | {n} | {cur.get(t, 0)} ({cur.get(t, 0) / n:.0%}) | {c} ({c / n:.0%}) |")
    weak = [t for t, n, c in typ_rec if n and c / n < target]
    if weak:
        names = ", ".join(t for t in weak)
        lines += ["", f"Recall for {names} is under the {target:.0%} target. A separate rule built for "
                  f"that pattern is usually a better fix than lowering the threshold for everyone."]
    lines += ["", "## Above- and below-the-line testing", "",
              f"Samples of up to {SAMPLE_SIZE} customers from {BAND:.0%} above and {BAND:.0%} below "
              f"{money(rec['threshold'])}, reviewed for whether the activity was truly suspicious.", "",
              "| Band | Customers in band | Sampled | Productive | Productive rate |", "|---|---|---|---|---|"]
    for name, label in (("ATL", f"Above the line ({money(rec['threshold'])} to {money(rec['threshold'] * (1 + BAND))})"),
                        ("BTL", f"Below the line ({money(rec['threshold'] * (1 - BAND))} to {money(rec['threshold'])})")):
        s = samples[name]
        lines.append(f"| {label} | {s['population']} | {s['sampled']} | {s['productive']} | {s['rate']:.0%} |")
    atl, btl = samples["ATL"]["rate"], samples["BTL"]["rate"]
    verdict = ("The below-the-line sample is much less productive than the above-the-line sample, "
               "which supports keeping the threshold where it is." if btl < atl / 2 else
               "The below-the-line sample is still fairly productive, so a lower threshold is worth testing.")
    lines += ["", verdict, "", "## Best rule for each window", "",
              f"The lowest-alert rule in each window that meets {target:.0%} recall.", "",
              "| Window | Threshold | Recall | Alerts per month | Precision |", "|---|---|---|---|---|"]
    for days in WINDOWS:
        best = recommend([g for g in grid if g["window_days"] == days], target)
        if best:
            lines.append(f"| {days_label(days)} | {money(best['threshold'])} | {best['recall']:.1%} | "
                         f"{best['alerts_per_month']:,} | {best['precision']:.1%} |")
        else:
            lines.append(f"| {days_label(days)} | none reach {target:.0%} | - | - | - |")
    lines += ["", "![Recall vs. workload](recall_vs_alerts.png)", "",
              "Full grid: [`threshold_grid.csv`](threshold_grid.csv)"]
    return "\n".join(lines) + "\n"


def run(target: float = 0.90, data_dir: Path = DATA, out_dir: Path = REPORTS) -> dict:
    db = load(data_dir)
    grid = [evaluate(db, t, d) for d in WINDOWS for t in THRESHOLDS]
    rec = recommend(grid, target)
    current = evaluate(db, *CURRENT_RULE)
    typ_cur = by_typology(db, *CURRENT_RULE)
    typ_rec = by_typology(db, rec["threshold"], rec["window_days"]) if rec else []
    samples = line_samples(db, rec["threshold"], rec["window_days"]) if rec else {}
    out_dir.mkdir(exist_ok=True)
    with open(out_dir / "threshold_grid.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(grid[0]))
        w.writeheader()
        w.writerows(grid)
    chart(grid, rec, out_dir / "recall_vs_alerts.png")
    (out_dir / "report.md").write_text(report(grid, rec, current, typ_rec, typ_cur, samples, target), encoding="utf-8")
    return {"grid": grid, "recommended": rec, "current": current, "samples": samples}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target-recall", type=float, default=0.90)
    args = ap.parse_args()
    result = run(args.target_recall)
    rec = result["recommended"]
    if rec:
        print(f"Recommended: ${rec['threshold']:,.0f} in {rec['window_days']} days "
              f"(recall {rec['recall']:.1%}, {rec['alerts_per_month']} alerts/month)")
    else:
        print("No rule met the recall target")
    print("Wrote reports/report.md, reports/threshold_grid.csv and reports/recall_vs_alerts.png")


if __name__ == "__main__":
    main()
