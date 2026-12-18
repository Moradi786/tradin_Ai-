# Legacy quality v2 — evaluation branch only

Base: d9bea6d4d75c522842aa6504ea92dc8608134166 (live rule revision 4036c2e9c012).
Do NOT merge or deploy this branch during the ongoing legacy-ab-2026-12-18
study. No Render config or Turso data was changed for this candidate.
The branch uses a separate audit run key if it is later deployed; that audit
retains the original 0df406fdf9a9 reference, not the current-vs-v2 reference
used by the historical jobs. No trade execution.

- EARLY: verified recent OI, sustained true taker pressure, closed candle response.
- PRE: fix 29 closed candles vs required 30; volume, OI, flow and RSI all required,
  recent compression and response confirmation.
- ROT/DUMP: same timestamp BTC relative strength, minimum relative 15m/1h
  gains, distinguish BTC falling regime, consistent flow, OI and pressure.
- WEAK: 30 closed candles, at least 10% volume contraction, valid OI/flow and
  structure/divergence. Not a reversal or trade instruction.
- LEVEL EARLY: fresh contiguous 4h range plus sustained 15m pressure/response.
- LEVEL WATCH: neutral, 20 4h candles, 0.8%, 1.2x, 30 min default cooldown
  unchanged; valid complete contiguous level data, directional candidates
  outrank neutral watch.
- BREAKOUT: 4h close location, flow, pressure, and ATR extension cap.
- LONG/SHORT: symmetric valid rising OI, coherent flow, sustained pressure and
  closed candle response, in addition to the existing strict conditions.

Archive workflows compare identical UTC close observations and default settings
for 90 days ending 2026-12-16 (exclusive). Their last 30 days are a separate
chronological slice, not independent forward validation. Level replay uses
five symbols and OI replay uses three; public Binance archived taker flow is
a proxy, not the complete live scanner. Candidate counts and 1h/4h/24h endpoint
outcomes are reported separately. Neutral uses absolute 2% movement; directionals
use +/-1.5%; WEAK uses continuation of previous move >=1.5% as adverse.
Missing endpoints are MISSING. ROT/DUMP are relative BTC outcomes in shadow
audit; historical dominance and other point-in-time market inputs are missing,
so ROT, DUMP, LONG and SHORT cannot be validly backtested here. Synthetic tests
exercise their branches, not real-world precision. Strict data validation may
reduce coverage materially, especially when Binance is blocked; measure live
coverage, timing and RAM before deployment. No claim of increased accuracy
until comparable outcomes exist.
