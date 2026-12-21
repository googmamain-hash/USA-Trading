# FADE-V2 spec — rewritten fade + range-scaled risk (FROZEN 2026-12-16)

Answers micro-DNA V3 (fade stops from the overrun distribution) and V7
(scale risk by prior-day range). Any change = new arm, never an edit.

## Trigger (shared by all arms)
- ORB30 range: 09:30–10:00 ET high/low. Skip if range < 0.25× ATR$ (same filter).
- Signal: first 5-min close outside the range. Fade = enter opposite direction
  at that close. One entry per session max.

## Arms
| Arm | Stop | Target | Risk | Exit |
|---|---|---|---|---|
| FADE2 | 1.0× range from entry (short: entry + range; long: entry − range) | 2R | Fixed $500 | 15:55 ET |
| FADE2_HOLD | — | — | Fixed $500 | 15:55 ET only |
| FADE2_RS | 1.0× range from entry | 2R | $500 × clamp(prev_range$/ATR$, 0.5, 1.5) | 15:55 ET |
| ORB30_RS | Opposite range edge (unchanged ORB30_BREAK) | 2R | $500 × clamp(prev_range$/ATR$, 0.5, 1.5) | 15:55 ET |

Rationale: M4 false-break overrun median 0.56× range, 80th 1.05× — a 1.0×-range
stop survives ~80% of false breaks by construction. V1's 0.17×-ATR edge was the
failure point. RS arms isolate the V7 scaling effect (FADE2 vs FADE2_RS;
ORB30_BREAK history vs ORB30_RS).

## Costs / sizing
Same as ORB spec: $0.005 commission + $0.01 slippage/share/side; shares =
floor(risk / |entry − stop|). prev_range$ = prior session high − low;
ATR$ = ATR20% × prior close.

## Promotion bar (not met: ~49 sessions/symbol)
≥300 sessions, positive in BOTH halves on BOTH tapes, beats fixed-risk twin
(for RS arms), max DD tolerable. If FADE2 wins and ORB30_RS doesn't improve on
ORB30_BREAK, V7 is rejected.
