"""Single-attempt transport; no automatic retries or secret logging."""
import aiohttp
import core

async def send(message):
    token=core.TELEGRAM_BOT_TOKEN
    chat=core.TELEGRAM_CHAT_ID
    if not token or not chat or not isinstance(message,str) or not 0<len(message)<=4096:
        return None
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.post("https://api.telegram.org/bot"+token+"/sendMessage",json={"chat_id":chat,"text":message},allow_redirects=False) as response:
                if response.status!=200: return None
                data=await response.json()
                if data.get("ok") is not True: return None
                mid=data.get("result",{}).get("message_id")
                return mid if type(mid) is int and mid>0 else None
    except Exception:
        return None
