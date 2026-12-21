# LAST30 — opening-drive variants (spec strategies/last30_opening_drive_spec.md)

## A. exit timing after signal (R30<0, buy 15:59 close)

| exit | n | mean | t | H1 / H2 |
|---|---:|---:|---:|---|
| 09:30 open (base) | 6060 | +0.106% | +6.56 | +0.073 / +0.138 |
| 09:34 close (5-min drive) | 6060 | +0.135% | +8.27 | +0.101 / +0.168 |
| 09:44 close | 6060 | +0.123% | +7.16 | +0.086 / +0.160 |
| 09:59 close (30-min) | 6060 | +0.149% | +8.21 | +0.101 / +0.198 |
| 10:29 close | 6060 | +0.143% | +7.23 | +0.094 / +0.192 |
| 10:59 close | 6060 | +0.138% | +6.73 | +0.094 / +0.182 |
| next 15:59 close | 6060 | +0.186% | +7.22 | +0.102 / +0.269 |

## B. signal-day opening drive (first-30m) split

| condition | n | mean | t | H1 / H2 |
|---|---:|---:|---:|---|
| R30<0 & first30 up (fade) | 3145 | +0.113% | +5.63 | +0.084 / +0.141 |
| R30<0 & first30 down (weak day) | 2895 | +0.096% | +3.73 | +0.052 / +0.139 |

## C. next-open gap sign split (R30<0 nights)

| condition | n | mean | t | H1 / H2 |
|---|---:|---:|---:|---|
| gap up nights → exit open | 3512 | +0.737% | +40.80 | +0.548 / +0.925 |
| gap down nights → exit open | 2548 | -0.764% | -41.73 | -0.584 / -0.944 |
| gap up nights → hold to 09:59 | 3512 | +0.752% | +34.58 | +0.564 / +0.940 |
| gap down nights → hold to 09:59 | 2548 | -0.681% | -30.24 | -0.539 / -0.824 |

## Reading (2026-12-18)
- Exit timing gains are NOT alpha: conditional open→09:59 +0.045% vs unconditional +0.029%
  → incremental +0.016% (t≈1.28). Same for 09:34 (+0.016%, t 2.17 borderline) and next close (+0.041%, t 1.66).
  Holding longer simply earns the normal morning drift.
- Signal-day opening drive: fade +0.113% (t 5.63) vs weak-day +0.096% (t 3.73) — no difference.
- Gap sign: hold-to-09:59 after gap-down +0.085% vs unconditional +0.065% (diff +0.020%); gap-up +0.015%.
- Base re-measured at the TRUE 09:30 open (as the paper log settles): +0.106%/trade, t 6.56, H1 +0.073 / H2 +0.138.
- Verdict: no opening-drive variant improves the frozen rule; exit at the open stays.
