"""Make six months of synthetic cash deposits at crypto kiosks, plus confirmed cases.

Most customers are ordinary: a few deposits a month. Some are heavy but legitimate users.
A small share are confirmed cases from three typologies:

- scam victims, whose deposits climb over one to three weeks as a scammer pushes them
- structurers, who keep each deposit under $10,000 but keep coming back
- money mules, who make frequent mid-size deposits for someone else

Nothing here comes from a real customer or a former employer.
"""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SEED = 1219
START = datetime(2026, 5, 1)
DAYS = 184  # May through October 2026
N_CUSTOMERS = 3000

MIX = [  # profile, share of customers
    ("ordinary", 0.80),
    ("heavy_legit", 0.12),
    ("scam_victim", 0.035),
    ("structurer", 0.02),
    ("mule", 0.025),
]


def ts(rng, day: float) -> str:
    t = START + timedelta(days=day, hours=rng.uniform(7, 22))
    return t.strftime("%Y-%m-%d %H:%M:%S")


def deposits(rng: random.Random, profile: str) -> list:
    out = []
    if profile == "ordinary":
        for _ in range(rng.randint(1, 10)):
            out.append((rng.uniform(0, DAYS), round(rng.choice([rng.uniform(20, 500), rng.uniform(500, 2500)]), 2)))
        if rng.random() < 0.12:  # the occasional honest big week: a bonus, a tax refund, a car sale
            d = rng.uniform(0, DAYS - 7)
            for k in range(rng.randint(2, 5)):
                out.append((d + k * rng.uniform(0.5, 2), round(rng.uniform(2000, 6000), 2)))
    elif profile == "heavy_legit":
        for _ in range(rng.randint(20, 60)):
            out.append((rng.uniform(0, DAYS), round(rng.uniform(300, 4500), 2)))
    elif profile == "scam_victim":
        d = rng.uniform(10, DAYS - 25)
        amount = rng.uniform(800, 2500)
        span = rng.uniform(7, 21)
        for k in range(rng.randint(4, 9)):
            out.append((d + k * span / 8, round(min(amount, 9800), 2)))
            amount *= rng.uniform(1.2, 1.7)
    elif profile == "structurer":
        d = rng.uniform(0, DAYS - 40)
        for k in range(rng.randint(3, 8)):
            d += rng.uniform(1, 6)
            out.append((d, round(rng.uniform(7000, 9900), 2)))
    elif profile == "mule":
        d = rng.uniform(0, DAYS - 45)
        for k in range(rng.randint(8, 20)):
            d += rng.uniform(0.5, 3)
            out.append((d, round(rng.uniform(800, 3500), 2)))
    return [(day, amt) for day, amt in out if 0 <= day < DAYS]


def main():
    rng = random.Random(SEED)
    txns, cases, n = [], [], 0
    for i in range(N_CUSTOMERS):
        cid = f"K{20000 + i}"
        profile = rng.choices([m[0] for m in MIX], weights=[m[1] for m in MIX])[0]
        for day, amt in sorted(deposits(rng, profile)):
            n += 1
            txns.append({"txn_id": f"T{n:06d}", "customer_id": cid, "txn_time": ts(rng, day), "amount_usd": amt})
        if profile in {"scam_victim", "structurer", "mule"}:
            cases.append({"customer_id": cid, "typology": profile.replace("_", " "), "outcome": "SAR filed"})
    txns.sort(key=lambda t: (t["customer_id"], t["txn_time"]))
    DATA.mkdir(exist_ok=True)
    with open(DATA / "transactions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(txns[0]))
        w.writeheader()
        w.writerows(txns)
    with open(DATA / "confirmed_cases.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(cases[0]))
        w.writeheader()
        w.writerows(cases)
    print(f"Wrote {len(txns):,} deposits for {N_CUSTOMERS:,} customers and {len(cases)} confirmed cases")


if __name__ == "__main__":
    main()
