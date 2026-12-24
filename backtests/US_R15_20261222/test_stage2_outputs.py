#!/usr/bin/env python3
"""Output-invariant tests for Stage 2 PEAD reproduction (reads R15 CSVs only)."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parent


class Stage2OutputTests(unittest.TestCase):
    def test_volume_split(self):
        ev = pd.read_csv(OUT / "stage2_pead_events.csv")
        self.assertEqual(len(ev), 7876)
        vc = ev.vclass.value_counts().to_dict()
        self.assertEqual(vc, {"PASS": 7759, "FAIL_VALID": 51, "UNKNOWN": 66})
        funnel = pd.read_csv(OUT / "stage2_volume_funnel.csv").set_index("step")["n"].to_dict()
        self.assertEqual(funnel["volume_pass"], 7759)
        self.assertEqual(funnel["volume_fail_valid"], 51)
        self.assertEqual(funnel["volume_unknown"], 66)
        self.assertEqual(funnel["volume_eligible"], 7810)
        self.assertEqual(funnel["r14_placebo_all_nonpass"], 117)
        reasons = pd.read_csv(OUT / "stage2_volume_unknown_reasons.csv")
        self.assertEqual(int(reasons["n"].sum()), 66)

    def test_r14_reconciliation_exact(self):
        rec = json.loads((OUT / "stage2_r14_reconciliation.json").read_text())
        self.assertTrue(rec["counts"]["counts_match_r14"])
        self.assertTrue(len(rec["metrics"]) >= 9)
        self.assertTrue(all(m.get("exact") for m in rec["metrics"]), rec["metrics"])

    def test_arms_and_robustness_outputs(self):
        arms = pd.read_csv(OUT / "stage2_pead_arms.csv")
        for arm in ("ALL_STRONG", "VOL_ELIGIBLE", "VOL_PASS", "VOL_FAIL_VALID", "VOL_UNKNOWN"):
            for cost in (2, 5, 10):
                self.assertEqual(len(arms[(arms.arm == arm) & (arms.cost_bp == cost)]), 1)
        p5 = arms[(arms.arm == "VOL_PASS") & (arms.cost_bp == 5)].iloc[0]
        self.assertEqual(int(p5.events), 7759)
        self.assertAlmostEqual(p5.mean_bp, 17.92112092224863, places=9)
        self.assertAlmostEqual(p5.hac10, 1.834068761936996, places=9)
        for c in ("port_dd", "pf", "win_pct", "eqdate_bp", "first_bp", "second_bp"):
            self.assertTrue(pd.notna(p5[c]))
        self.assertEqual(len(arms[arms.arm == "VOL_FAIL_VALID"]), 3)
        self.assertEqual(int(arms[(arms.arm == "VOL_FAIL_VALID") & (arms.cost_bp == 5)].iloc[0].events), 51)
        self.assertEqual(int(arms[(arms.arm == "VOL_UNKNOWN") & (arms.cost_bp == 5)].iloc[0].events), 66)
        inc = pd.read_csv(OUT / "stage2_pead_incremental.csv")
        row = inc[(inc.arm_a == "VOL_PASS") & (inc.arm_b == "VOL_ELIGIBLE") & (inc.cost_bp == 5)].iloc[0]
        self.assertAlmostEqual(row.eqdate_diff_bp, 0.517, places=2)
        self.assertLess(row.hac10, 2.0)
        rob = pd.read_csv(OUT / "stage2_pead_robustness.csv").set_index("arm")
        self.assertAlmostEqual(rob.loc["VOL_FAIL_VALID", "mean_bp_5"], -167.236, places=2)
        self.assertAlmostEqual(rob.loc["VOL_FAIL_VALID", "mean_drop_worst5_events_bp"], -33.65, places=1)
        conc = pd.read_csv(OUT / "stage2_pead_concentration.csv").set_index("arm")
        self.assertLess(conc.loc["VOL_PASS", "top10_date_share_pct"], 5.0)
        self.assertGreater(conc.loc["VOL_UNKNOWN", "top10_date_share_pct"], 90.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
