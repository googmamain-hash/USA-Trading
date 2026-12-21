"""Build the MATCH/DIFFER comparison tables for VERIFY.md."""
import json

BASE = r"C:\USA Trading\backtests\local_ai_phase2_20261220"
s6 = json.load(open(BASE + "\\verify6_out.json"))
s7 = json.load(open(BASE + "\\verify7_out.json"))


def cmp(label, mine, codex, nd=2, tol=None):
    if tol is None:
        tol = 0.5 * 10 ** -nd
    if isinstance(codex, int):
        ok = mine == codex
        a, b = str(mine), str(codex)
    else:
        ok = abs(mine - codex) <= tol
        a, b = f"{mine:.{nd}f}", f"{codex:.{nd}f}"
    return f"{'MATCH' if ok else 'DIFFER'} | {label} | mine {a} | Codex {b}"


rows7 = []
H = ["H1", "H2", "pooled"]
c7 = {
    "signal trades": (261, 296, 557),
    "signal net bp": (0.66, -0.70, -0.064),
    "net t": (0.47, -0.57, -0.07),
    "lift vs unconditional bp": (2.24, 1.03, 1.59),
    "lift t": (1.75, 0.95, 1.91),
    "mean prior 60-session beta": (0.125, 0.154, 0.141),
    "max drawdown USD": (332.0, 479.0, 510.0),
}
for i, h in enumerate(H):
    r = s7[h]
    rows7.append(cmp(f"#7 {h} signal trades", r["signal"]["n"], c7["signal trades"][i], 0))
    nd = 3 if h == "pooled" else 2
    rows7.append(cmp(f"#7 {h} signal net bp", r["signal"]["mean"], c7["signal net bp"][i], nd))
    rows7.append(cmp(f"#7 {h} net t", r["signal"]["t"], c7["net t"][i], 2))
    rows7.append(cmp(f"#7 {h} lift bp", r["lift_vs_unconditional"]["mean"],
                     c7["lift vs unconditional bp"][i], 2))
    rows7.append(cmp(f"#7 {h} lift t", r["lift_vs_unconditional"]["t"], c7["lift t"][i], 2))
    rows7.append(cmp(f"#7 {h} mean beta", r["mean_beta"], c7["mean prior 60-session beta"][i], 3))
    rows7.append(cmp(f"#7 {h} max drawdown USD", r["max_drawdown"], c7["max drawdown USD"][i], 0))
rows7.append(cmp("#7 pooled win rate %", s7["pooled"]["win"] * 100, 50.6, 1))
rows7.append(cmp("#7 eligible rows (ETF missing / total)", s7["rows_ok"], 2480, 0))
rows7.append(cmp("#7 rows missing both-leg pair", len(s7["missing_pair_dates"]), 2, 0))
rows7.append("#7 missing pair dates: " + ", ".join(s7["missing_pair_dates"]) +
             " (Codex: 9 and 16 March 2020)")

rows6 = []
c6 = {
    "base": {"H1": (9215, 152.47), "H2": (14009, 166.37), "pooled": (23224, 160.86)},
    "active": {"H1": (1209, 202.03), "H2": (1466, 206.68), "pooled": (2675, 204.58)},
    "low": {"H1": (316, 165.12), "H2": (325, 181.82), "pooled": (641, 173.59)},
    "high": {"H1": (244, 290.92), "H2": (378, 264.97), "pooled": (622, 275.15)},
}
names = {"base": "all usable non-earnings", "active": "same activity, any shock",
         "low": "<=1% shock", "high": ">=4% shock"}

for key, tag in [("earn_study_sp500", "study window"),
                 ("earn_lit_sp500", "literal frozen window")]:
    blk = s6["headline_" + key]
    for k in ["base", "active", "low", "high"]:
        for h in H:
            n, mean = c6[k][h]
            rows6.append(cmp(f"#6 [{tag}] {h} {names[k]} n", blk[h][k]["n"], n, 0))
            rows6.append(cmp(f"#6 [{tag}] {h} {names[k]} mean bp",
                             blk[h][k]["raw_mean"], mean, 2))

m = s6["matched_first_study"]
for h, (n, rv0, lift, t) in zip(H, [(244, 212.17, 78.76, 7.47), (378, 225.21, 39.75, 6.12),
                                    (622, 220.09, 55.05, 9.26)]):
    rows6.append(cmp(f"#6 [study window] matched {h} n", m[h]["n"], n, 0))
    rows6.append(cmp(f"#6 matched {h} control mean bp", m[h]["rv0_mean"], rv0, 2))
    rows6.append(cmp(f"#6 matched {h} lift bp", m[h]["lift"], lift, 2))
    rows6.append(cmp(f"#6 matched {h} lift t", m[h]["t"], t, 2))

st = s6["strict_study"]
for h, (n, lift, t) in zip(H, [(202, 21.29, 2.23), (335, 21.34, 3.20), (537, 21.32, 3.88)]):
    rows6.append(cmp(f"#6 [study window] strict {h} n", st[h]["n"], n, 0))
    rows6.append(cmp(f"#6 strict {h} lift bp", st[h]["lift"], lift, 2))
    rows6.append(cmp(f"#6 strict {h} lift t", st[h]["t"], t, 2))
rows6.append(cmp("#6 strict pooled prior mean bp", st["pooled"]["prior_mean"], 270.10, 2))
rows6.append(cmp("#6 strict pooled prior0 mean bp", st["pooled"]["prior0_mean"], 268.07, 2))
rows6.append(cmp("#6 strict pooled rv mean bp", st["pooled"]["rv_mean"], 258.08, 2))
rows6.append(cmp("#6 strict pooled rv0 mean bp", st["pooled"]["rv0_mean"], 236.76, 2))

r = s6["reconciliation"]
rows6.append(cmp("#6 all-inclusive rows", s6["all_inclusive"]["pooled"]["n"], 24015, 0))
rows6.append(cmp("#6 all-inclusive H1 rows/high", s6["all_inclusive"]["H1"]["n"], 9530, 0))
rows6.append(cmp("#6 all-inclusive H1 high count", s6["all_inclusive"]["H1"]["high"], 327, 0))
rows6.append(cmp("#6 all-inclusive H2 high count", s6["all_inclusive"]["H2"]["high"], 510, 0))
rows6.append(cmp("#6 eligible split-safe signal rows",
                 r["eligible_split_safe_signal_rows_before_path_filter"], 839, 0))
rows6.append(cmp("#6 incomplete-path signal rows",
                 r["signal_rows_with_incomplete_path"], 2, 0))
rows6.append(cmp("#6 signal rows after earnings (study window)",
                 r["signal_rows_after_earn_study_sp500"], 622, 0))
rows6.append(cmp("#6 signal dates after earnings (study window)",
                 r["signal_dates_after_earn_study_sp500"], 510, 0))
rows6.append(cmp("#6 signal rows after earnings (literal window)",
                 r["signal_rows_after_earn_lit_sp500"], 622, 0))
rows6.append("INFO | #6 earnings flags differing between literal and study window: "
             f"{s6['earn_source_agreement']['lit_vs_study_window']} rows")
rows6.append(cmp("#6 earnings flags: earnings_sp500 vs earnings_dates (literal window)",
                 s6["earn_source_agreement"]["lit_sp500_vs_lit_dates"], 0, 0))

print("=== #7 ===")
print("\n".join(rows7))
print("\n=== #6 ===")
print("\n".join(rows6))

open(BASE + "\\compare_out.txt", "w", encoding="utf-8").write(
    "=== #7 ===\n" + "\n".join(rows7) + "\n\n=== #6 ===\n" + "\n".join(rows6) + "\n")
