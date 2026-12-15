"""Standalone V99 paper bot. This entry point never starts legacy scanners."""
import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Response
import core
import tracker
import v99_delivery
import v99_shadow
import v99_stream

log = logging.getLogger(__name__)


async def initialize():
    if os.getenv("V99_TELEGRAM", "0") == "1":
        if not (core.TELEGRAM_BOT_TOKEN.strip() and core.TELEGRAM_CHAT_ID.strip()):
            raise RuntimeError("Telegram needs both a bot token and chat ID")
    if bool(tracker.TURSO_DATABASE_URL) != bool(tracker.TURSO_AUTH_TOKEN):
        raise RuntimeError("Incomplete Turso credentials")
    if not tracker.TURSO_DATABASE_URL:
        path = Path(os.getenv("V99_DB_PATH", "./v99-cache/paper.sqlite"))
        path.parent.mkdir(parents=True, exist_ok=True)
        tracker.use_local_journal(path)
    await v99_shadow.init(standalone=True)
    if not v99_shadow._ready or not await v99_delivery.init():
        raise RuntimeError("V99 journal unavailable")


async def settle():
    while True:
        try:
            await v99_shadow.check_pending()
        except Exception as exc:
            log.warning("V99 paper settlement deferred (%s)", type(exc).__name__)
        await asyncio.sleep(300)


@asynccontextmanager
async def lifespan(app):
    try:
        await initialize()
        tasks = [asyncio.create_task(v99_shadow.worker()), asyncio.create_task(settle())]
        app.state.tasks = tasks
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        if core.http_session and not core.http_session.closed:
            await core.http_session.close()


app = FastAPI(title="V99 paper signals", lifespan=lifespan)


@app.api_route("/", methods=["GET", "HEAD"])
async def health():
    now = int(time.time())
    cutoff = now // 3600 * 3600
    symbols = [s+"USDT" for s in v99_shadow.SYMBOLS]
    ready = sum(v99_shadow._history_status.get(s) == (18000, cutoff-60) for s in symbols)
    fresh = sum(1 for s in symbols if v99_stream.buffers.get(s)
                and 0 <= now-max(v99_stream.buffers[s]) < 180)
    tasks = getattr(app.state, "tasks", [])
    running = len(tasks) == 2 and all(not task.done() for task in tasks)
    return dict(mode="paper", execution=False, running=running,
                storage="sqlite" if tracker._local_path else "turso",
                telegram_enabled=os.getenv("V99_TELEGRAM","0")=="1",
                symbols=len(symbols), current_histories=ready, fresh_streams=fresh,
                binance_paused=core.binance_blocked())


@app.get("/ready")
async def readiness(response: Response):
    status = await health()
    try:
        journal = await tracker._execute("SELECT 1 FROM v99_setups LIMIT 1") is not None
    except Exception:
        journal = False
    status["journal_available"] = journal
    status["ready"] = bool(journal and status["running"] and status["current_histories"])
    if not status["ready"]:
        response.status_code = 503
    return status


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT","8000")))
