# Selective candidate — no deployment

Created from tested Quality V2 (8ceaa67a4648125b43c16f3153c1ac32beb146c1).
Only adopt the V3 Level Watch contact/approach and rejected-direction filter.
Keep V2 EARLY and PRE unchanged; other rules also unchanged from V2.
V3 experimental branch remains preserved for reproduction.

90-day fixed-window replay (end 2026-12-16 exclusive):
- LEVEL_WATCH V2 866 candidates, 18/866 (1h), 96/866 (4h), 372/857 (24h).
  V3 657 candidates, 18/657 (1h), 76/657 (4h), 291/650 (24h).
  Rates improved, absolute positive opportunities fell at 4h/24h.
- Expanded independent-symbol replay: 8 symbols, 68,312 matched OI frames.
  EARLY V2 54 candidates, 3/53 1h,11/53 4h,25/53 24h.
  V3 80 candidates,4/79 1h,14/79 4h,36/79 24h. Rates lower on combined dataset.
  PRE V2 17 candidates,3/17,4/17,4/17 (1h/4h/24h), 4 losses at 24h.
  V3 18 candidates,2/18,2/18,2/18, 6 losses at 24h.
  Reject EARLY/PRE V3 variants pending better evidence. Small samples.
- These results are isolated rule-stage, not a fresh out-of-sample validation
  or a trading simulation. Additional symbols are a separate cross-sectional check
  over the same dates. Missing outcomes are excluded from denominators.
- Actual ROT/DUMP/LONG/SHORT full-rule historic result unknown; conditional
  V3 job 50391958588 is not a real signal backtest.
- No Render/Turso actions, neither branch is deployed; don't interrupt current
  legacy-ab-2026-12-18 run. RAM and scanner conflicts of the selective candidate
  have not been verified live. No trades.
