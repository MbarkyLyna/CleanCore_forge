"""DEMO DATA ONLY. Writes a synthetic invoice extract in the exact format ingest.py expects, so you can try the
pipeline without access to real data. It is never used by `make analytics`, and the dashboard says so when
the latest load came from it.

    python analytics/demo_data.py [--out analytics/demo/demo_invoices.csv]
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DEMO_PREFIX = "demo_"      # the dashboard shows a DEMO banner for files with this prefix


def make_frame(seed=42, months=36, start="2023-01-01", suppliers=12, cost_centers=8, per_month=3000):
    rng = np.random.default_rng(seed)
    sup = pd.DataFrame({
        "supplier_id": [f"S{i:03d}" for i in range(1, suppliers + 1)],
        "supplier_name": [f"Demo Supplier {i:02d}" for i in range(1, suppliers + 1)],
        "country": rng.choice(["DE", "FR", "GB", "US", "TN"], suppliers),
        "category": rng.choice(["IT", "Facilities", "Logistics", "Consulting"], suppliers)})
    cc = pd.DataFrame({
        "cost_center_id": [f"CC{i:02d}" for i in range(1, cost_centers + 1)],
        "cost_center_name": [f"Demo Cost Center {i:02d}" for i in range(1, cost_centers + 1)],
        "department": rng.choice(["Finance", "Operations", "Sales", "R&D"], cost_centers)})
    weights = rng.dirichlet(np.ones(suppliers))
    parts = []
    for m, first in enumerate(pd.date_range(start, periods=months, freq="MS")):
        n = int(per_month * (1 + 0.004 * m) * (1 + 0.25 * np.sin(2 * np.pi * m / 12)))
        days = rng.integers(0, first.days_in_month, n)
        parts.append(pd.DataFrame({
            "invoice_date": (first + pd.to_timedelta(days, unit="D")).strftime("%Y-%m-%d"),
            "supplier_idx": rng.choice(suppliers, n, p=weights),
            "cc_idx": rng.integers(0, cost_centers, n),
            "amount": [f"{a:.2f}" for a in rng.lognormal(6.5, 0.8, n)]}))
    f = pd.concat(parts, ignore_index=True)
    f.insert(0, "invoice_id", [f"DEMO-{i:07d}" for i in range(1, len(f) + 1)])
    out = f.join(sup.iloc[f.pop("supplier_idx")].reset_index(drop=True)).join(cc.iloc[f.pop("cc_idx")].reset_index(drop=True))
    out["currency"] = "EUR"
    return out[["invoice_id", "invoice_date", "supplier_id", "supplier_name", "cost_center_id", "cost_center_name",
                "amount", "currency", "country", "category", "department"]]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(HERE / "demo" / f"{DEMO_PREFIX}invoices.csv"))
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    frame = make_frame()
    frame.to_csv(out, index=False)
    print(f"wrote {len(frame)} DEMO invoices to {out}")


if __name__ == "__main__":
    main()
