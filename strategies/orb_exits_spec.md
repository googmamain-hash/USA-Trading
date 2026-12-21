# ORB-EXITS spec — binding exits on the ORB30 entry (FROZEN 2026-12-16)

The 2R target binds 4 times in 87 ORB30_BREAK trades — exits are untested, not
proven unnecessary. Same trigger/stop/sizing/costs as orb_atr_spec.md; only the
exit rule changes. Any change = new arm, never an edit.

## Shared
Entry: first 5-min close outside the 09:30–10:00 range (skip if range <
0.25× ATR$). Initial stop: opposite range edge. Risk $500 fixed
(scaling already tested separately). Costs 1.5c/share/side. Time exit 15:55 ET.
One entry per session. Within-bar ambiguity (both stop and target touched):
stop fills first (conservative).

## Arms
| Arm | Exit rule |
|---|---|
| ORB30_TP1R | Target 1R from entry. Tests whether a reachable target beats hold-to-close. |
| ORB30_TRAIL | Breakeven-plus trail: once favorable excursion ≥ +1R, stop → entry. Thereafter stop trails the running extreme by 1.0×R (long: highest-high − R; short: lowest-low + R). No profit target. Tests whether letting winners run with protection beats fixed targets. |

## Baselines (already run, read off prior reports)
ORB30_BREAK (2R, +8.14 SPY / +6.80 QQQ) and ORB30_HOLD (+7.57 / +5.58).

## Promotion bar (not met)
≥300 sessions, positive in BOTH halves on BOTH tapes, beats HOLD after costs
with tolerable DD. If TP1R wins only via win-rate with degraded expectancy, or
TRAIL only in H2, neither promotes.
