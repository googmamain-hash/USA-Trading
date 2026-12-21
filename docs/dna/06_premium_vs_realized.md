# DNA 06 — Does the ATM straddle premium cover the realized move? (SPY)

Timestamp-matched morning ATM straddle vs that session's |close-to-close| and high-low range; n=104 (near-expiry ≤7 DTE: n=33).

## ALL (n=104)
mean premium 2.34% vs mean |ret| 0.77% vs mean range 1.09%.
premium covers |close-to-close|: 93.3%; covers full range: 88.5%. corr(premium, |ret|) = 0.13.

## H1 (n=63)
mean premium 2.11% vs mean |ret| 0.54% vs mean range 0.77%.
premium covers |close-to-close|: 95.2%; covers full range: 92.1%. corr(premium, |ret|) = 0.12.

## H2 (n=41)
mean premium 2.71% vs mean |ret| 1.12% vs mean range 1.58%.
premium covers |close-to-close|: 90.2%; covers full range: 82.9%. corr(premium, |ret|) = 0.01.

Near-expiry (≤7 DTE, n=33): mean premium 1.90% vs mean |ret| 0.96% vs mean range 1.43%; covers close 81.8%, covers range 66.7%.

**Verdict:** full-sample cover rates mix 30-day time value into a 1-day question — use the near-expiry subset for any sell-premium sizing; H1/H2 agree in direction (95/90% close cover).
