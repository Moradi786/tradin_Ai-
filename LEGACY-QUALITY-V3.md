# Legacy Quality V3 — isolated candidate

Base is the tested Quality V2 commit 8ceaa67a4648125b43c16f3153c1ac32beb146c1.
Do not merge or deploy during legacy-ab-2026-12-18; this branch is offline only.
No Render or Turso change. A distinct audit run key prevents mixing with prior
study if separately approved for deployment.

- EARLY is neutral: sustained verified taker participation, recent volume,
  sufficient candle range (>= 0.5 ATR) and capped body (<=1.5 ATR);
  no need to have a bullish/bearish candle-close direction already.
- PRE retains four confirmations, validated OI/flow, two compression windows,
  trend and RSI. Allows controlled expansion up to existing 2.5x cap when
  candle body <=0.5 ATR; directional half-range close, body <=ATR.
  ATR-adaptive distance (default 0.5%, cap 0.8% with default config).
- LEVEL WATCH retains 20 closed 4h candles, 0.8%, 1.2x, 30 min, no direction
  and priority of directional candidates. New neutral requires real recent
  approach or intrabar contact, excludes failed directional setups masquerading
  as neutral.
- All other candidate rules unchanged from V2.

The 90-day workflow compares 4036c2e9c012, V2, V3 on the identical frozen
historical date span ending 2026-12-16 exclusive, and separately exports
last-30-day outcomes. This period was already observed during prior work,
so it is not independent validation; do not infer prospective accuracy.

The missing-market job separately replays ROT/DUMP/LONG/SHORT conditional
on a hypothetical favorable market gate. Price, relative BTC, OI, candle
taker flow, multi-timeframe RSI and structure are historical. The assumed
market gates are explicitly counterfactual, NOT observed dominance/score.
Actual full-rule coverage=0 and actual precision=UNKNOWN. Ends missing are
excluded from rates, not scored as losses. ROT/DUMP use relative BTC return.
This is isolated rule-stage analysis, not a reconstruction of actual candidate
conflicts, delivery, news/sentiment, AI veto, or executed trades.
Do not deploy based on these results alone; compare live coverage, timing, RAM.
