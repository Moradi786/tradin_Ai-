"""An explicitly requested one-off Telegram connectivity check, never a signal."""
import logging
import os
import re
import time

import core
import tracker
import v99_telegram

log = logging.getLogger(__name__)
status = "off"


async def run():
    global status
    check = os.getenv("V99_TEST_ID", "").strip()
    if not check:
        status = "off"
        return status
    if not (re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", check) and
            core.TELEGRAM_BOT_TOKEN.strip() and core.TELEGRAM_CHAT_ID.strip()
            and tracker.TRACKING_ENABLED):
        status = "configuration_error"
        return status
    status = "journal_error"
    try:
        table = await tracker._execute("""CREATE TABLE IF NOT EXISTS v99_probe (
            check_id TEXT PRIMARY KEY, created INTEGER, state TEXT, message_id TEXT)""")
        if table is None:
            return status
        rows = await tracker._execute(
            "INSERT INTO v99_probe VALUES(?,?,'claimed',NULL) ON CONFLICT(check_id) DO NOTHING RETURNING state",
            [check, int(time.time())])
        if not rows:
            previous = await tracker._execute("SELECT state FROM v99_probe WHERE check_id=?", [check])
            if previous:
                status = previous[0][0]
            return status
        status = "unknown"
        mid = await v99_telegram.send("V99 | TEST ONLY\nTelegram delivery check from Render. No trading signal or order.")
        if type(mid) is int and mid>0:
            status = "accepted"
        saved = await tracker._execute(
            "UPDATE v99_probe SET state=?, message_id=? WHERE check_id=?",
            [status, str(mid) if status=="accepted" else None, check])
        if saved is None:
            log.warning("V99 test receipt could not be saved")
    except Exception as exc:
        log.warning("V99 delivery check interrupted (%s)", type(exc).__name__)
    finally:
        log.info("V99 Telegram delivery check: %s",status)
    return status
