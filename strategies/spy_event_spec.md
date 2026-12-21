# SPY event-crush spec (FROZEN 2026-12-16)

Ports the MCX NG EIA_PRE mechanism (sell into the scheduled vol event, exit
after the crush) to US scheduled events on the SPY tape. No new data needed.

## Events (all 8:30/14:00 ET, all inside the tape window)
CPI (8:30 ET): 2026-10-14, 2026-11-10, 2026-12-10. Entry = prior close.
FOMC decision (14:00 ET): 2026-10-28, 2026-12-09. Entry = prior close.
Note overlaps: FOMC Dec 9 k=2 exit = CPI Dec 10 (event-on-event, labelled).

## Arms (all: short ATM straddle at prior-close strike, close-mark proxy,
$0.10/leg slip, $4.88/straddle fees; winged = 10-pt wings, $500 risk)
| Arm | Exit | Tests |
|---|---|---|
| EVT_NAKED_K1 | Event-day close (replica of EIA_PRE k=1) | Raw mechanism |
| EVT_WINGED_K1 | Event-day close, $500 risk | Our book |
| EVT_NAKED_K2 | Second close after entry (replica of k=2) | MCX found k=2 weaker — check here |
| NONEVENT | Same rule entered 5 sessions before each event, exit next close | Placebo: is pre-event premium special? |

## DTE buckets: 0–3 / 4–7 / 8–14 / 15–30 / >30 at entry.
Naked arms report $/straddle (no R); winged reports R.

## Promotion bar (not met)
5 events ≈ 20–30 pairs — direction only. A pass earns USO/UNG collection
(the faithful EIA replica), not a book.
