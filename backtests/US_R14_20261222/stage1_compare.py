"""Stage 1 comparison: our reproduction vs the TimingReview reference CSVs (read-only)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from pathlib import Path

OUT = Path(__file__).resolve().parent
REF = Path("C:/Users/HOME/Documents/Codex/2026-12-21/new-chat-3/TimingReview")


def main():
    rows = []
    for mine, ref, keys in (("earnings", "earnings", ["test", "cost_bp"]),
                            ("portfolio", "portfolio", ["test", "cost_bp"]),
                            ("breadth", "breadth", ["count"])):
        a = pd.read_csv(OUT / f"stage1_{mine}.csv")
        b = pd.read_csv(REF / f"{ref}.csv")
        m = a.merge(b, on=keys, suffixes=("_ours", "_ref"), how="outer", indicator=True)
        only = m[m._merge != "both"]
        if len(only):
            print(mine, "KEY MISMATCH", only[keys].to_dict("records"))
        m = m[m._merge == "both"]
        num = [c[:-5] for c in m.columns if c.endswith("_ours") and (c[:-5] + "_ref") in m.columns]
        for c in num:
            x, y = m[c + "_ours"].to_numpy(float), m[c + "_ref"].to_numpy(float)
            d = float(np.nanmax(np.abs(x - y))) if len(x) else 0.0
            rows.append(dict(file=mine, column=c, n=len(m), max_abs_diff=d,
                             ok=bool(d <= 1e-3 or (np.isnan(x) & np.isnan(y)).all())))
        print(mine, "rows", len(m), "cols", len(num), "max diff", max(r["max_abs_diff"] for r in rows if r["file"] == mine))
    a = pd.read_csv(OUT / "stage1_overnights.csv")
    b = pd.read_csv(REF / "overnights.csv")
    ok = (len(a) == len(b)) and (a.date.astype(str).to_numpy() == b.date.astype(str).to_numpy()).all()
    print("overnights rows", len(a), len(b), "date-aligned", ok)
    for c in ("raw_basket", "all_names", "count"):
        d = float(np.nanmax(np.abs(a[c].to_numpy(float) - b[c].to_numpy(float))))
        rows.append(dict(file="overnights", column=c, n=len(a), max_abs_diff=d, ok=bool(d <= 1e-12)))
        print(" ", c, "max diff", d)
    comp = pd.DataFrame(rows)
    comp.to_csv(OUT / "stage1_comparison.csv", index=False)
    print("\nALL MATCH:", bool(comp.ok.all()), "| worst diff:", comp.max_abs_diff.max())


if __name__ == "__main__":
    main()
