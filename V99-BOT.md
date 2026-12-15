# V99 paper signal bot

Run one instance of the standalone service. It starts the V99 market worker and an independent 72-hour paper outcome checker. It does not start the older scanner, V7, Telegram polling, an AI provider workflow, or an order executor.

## Start

Use Python 3.11 in the repository root. Start with a clean environment and keep V99_TELEGRAM=0. No exchange keys are needed. The standalone command explicitly selects V99 regardless of the V99_ENABLED flag used by main.py.

```sh
python -m pip install -r requirements.txt
python v99_bot.py
```

For Render use the first command for build and the second for start. The service listens on PORT (default 8000). Use / for process health. A cold start needs 18,000 consecutive closed one-minute bars per symbol before a setup can qualify. Check /ready separately. It returns 503 until both tasks are running, the journal can be queried and at least one history covers the last closed UTC hour. Check current_histories and fresh_streams for partial coverage. Neither endpoint confirms Telegram delivery.

## Storage

Without Turso credentials, V99_DB_PATH defaults to ./v99-cache/paper.sqlite. Keep that file on persistent storage. For example, on a host with a persistent mount at /data, set V99_DB_PATH=/data/paper.sqlite and V99_CACHE_DIR=/data/candles. Losing the database loses paper history and duplicate protection. For Turso set both TURSO_DATABASE_URL and TURSO_AUTH_TOKEN. Supplying only one prevents startup. Do not share a journal with another running V99 instance.

From a second terminal in the same project with the same environment and database, inspect the latest ten saved previews and their delivery states.

```sh
python v99_bot.py --recent
```

## Alerts and outcomes

Paper recording is the default. Telegram requires explicit V99_TELEGRAM=1 plus TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in the host's secret settings. Keep secrets out of Git and logs. A configured chat is not proof of delivery. No startup test message is sent by default. To request one test only, set V99_TEST_ID to a new short identifier with persistent storage and the Telegram credentials configured. A unique journal claim prevents repeated attempts after restart. The test is independent of V99_TELEGRAM. The root health field telegram_test shows accepted only after Telegram returns a message ID. Remove the identifier after verification. The signal gate accepts fresh validated Binance data only. Alternative streams remain research only. Never substitute prices across venues. A venue restriction or incomplete data can prevent signals.

Models G and F are separate short setups. Both can appear in the same hour. Delivery claims are keyed by symbol, model and UTC setup time. Each qualifying setup can send at most once while the journal is retained. An unknown result is not retried automatically because Telegram may have accepted it. A sent record requires a returned message ID. The local preview is a paper illustration based on a reference price. The outcome uses the next minute after observation, recalculates targets, and waits for 72 hours of candles and funding coverage. Incomplete history stays pending. Paper results and delivered-message counts are different measures.

## Verification

Run the following in a clean checkout with no real credentials. The second command is for Linux or macOS and requires access to the public Binance historical archive.

```sh
python -m unittest discover -s tests -v
PYTHONPATH=.:tests python tests/v99_archive_smoke.py
```

The archive check replays BTCUSDT at 2026-01-19 00:00 UTC using the original detector and a simulated Telegram transport. It checks two model notifications, saved previews, and zero repeats after rescanning.
