# DNA 11 — ORB30 across VIX regimes (all tapes pooled)

775 ORB-family trades, 6 tapes; VIX = prior session close.
Question: does the entry survive calm markets, or only the volatile H2?

## R1. ORB30_BREAK by regime (the survivor arm)

| bucket | n | totalR | win% | PF | tapes contributing |
|---|---:|---:|---:|---:|---|
| LOW<18 | 73 | +13.60 | 58% | 1.80 | AAPL, MSFT, NVDA, QQQ, SPY, TSLA |
| MID18-22 | 104 | -5.71 | 47% | 0.80 | AAPL, MSFT, NVDA, QQQ, SPY, TSLA |
| HIGH>22 | 74 | +23.03 | 54% | 2.62 | AAPL, MSFT, NVDA, QQQ, SPY, TSLA |

## R2. All ORB30-family arms by regime (pooled tapes)

| arm | bucket | n | totalR | win% |
|---|---|---:|---:|---:|
| ORB30_BREAK | LOW<18 | 73 | +13.60 | 58% |
| ORB30_BREAK | MID18-22 | 104 | -5.71 | 47% |
| ORB30_BREAK | HIGH>22 | 74 | +23.03 | 54% |

| ORB30_RS | LOW<18 | 24 | +12.70 | 58% |
| ORB30_RS | MID18-22 | 37 | -9.53 | 41% |
| ORB30_RS | HIGH>22 | 24 | +11.10 | 54% |

| ORB30_TP1R | LOW<18 | 24 | +6.69 | 58% |
| ORB30_TP1R | MID18-22 | 37 | -0.79 | 46% |
| ORB30_TP1R | HIGH>22 | 24 | +7.10 | 58% |

| ORB30_TRAIL | LOW<18 | 24 | +9.66 | 58% |
| ORB30_TRAIL | MID18-22 | 37 | -5.78 | 43% |
| ORB30_TRAIL | HIGH>22 | 24 | +11.25 | 58% |

| ORB30_HOLD | LOW<18 | 73 | +10.13 | 58% |
| ORB30_HOLD | MID18-22 | 104 | -13.98 | 47% |
| ORB30_HOLD | HIGH>22 | 76 | +27.00 | 54% |

## Verdict: U-shaped, and every exit agrees

1. **ORB30 earns in LOW (+13.60R, PF 1.80) and HIGH (+23.03R, PF 2.62) VIX, and loses it in MID (−5.71R, PF 0.80).** All six tapes contribute to all three buckets — this is not one name's quirk.
2. **Every exit style draws the same U** (TP1R/TRAIL/HOLD/RS tables above: green–red–green). Exits don't move the edge between regimes; the trigger does.
3. **Reading: trends pay, chop bills.** LOW VIX here = the complacent October uptrend; HIGH = the Nov–Dec directed selloff; MID = the choppy transition between them. First-break follow-through is a trend phenomenon — in chop the break mean-reverts (but fading still lost overall, so the answer to chop is ABSENCE, not the fade).
4. **Consequence: gate on regime, not on hope.** A MID-VIX filter (stand down 18–22) would have kept +36.63R and skipped −5.71R on BREAK alone. That filter is now the prime candidate for the next frozen spec — proposed, not adopted: it was mined on this same window and must prove itself forward.
5. Five trades lack prior VIX (first session); +2.49R, immaterial.
