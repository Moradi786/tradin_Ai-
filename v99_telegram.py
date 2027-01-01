"""Single-attempt transport; no automatic retries or secret logging."""
import aiohttp
import core
import os

# Signal routing is independent from the command/menu chat.
SIGNAL_CHAT = os.getenv("SIGNAL_CHAT_ID", "").strip() or core.TELEGRAM_CHAT_ID
_topic = os.getenv("SIGNAL_THREAD_ID", "").strip()
SIGNAL_THREAD = int(_topic) if _topic.isdecimal() and int(_topic)>0 else None
if _topic and SIGNAL_THREAD is None:
    raise ValueError("Invalid SIGNAL_THREAD_ID")

def signal_destination():
    target = {"chat_id": SIGNAL_CHAT}
    if SIGNAL_THREAD is not None:
        target["message_thread_id"] = SIGNAL_THREAD
    return target


async def send(message):
    token=core.TELEGRAM_BOT_TOKEN
    chat=SIGNAL_CHAT
    if not token or not chat or not isinstance(message,str) or not 0<len(message)<=4096:
        return None
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.post("https://api.telegram.org/bot"+token+"/sendMessage",json={**signal_destination(),"text":message},allow_redirects=False) as response:
                if response.status!=200: return None
                data=await response.json()
                if data.get("ok") is not True: return None
                mid=data.get("result",{}).get("message_id")
                return mid if type(mid) is int and mid>0 else None
    except Exception:
        return None
