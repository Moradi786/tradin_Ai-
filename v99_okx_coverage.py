"""Read-only coverage report. Reconciled archive data is not certified live flow."""
import math
import tracker
def report(archive,live,end,count=1260):
    start=end-count*60
    def valid(rows):
        out=set()
        for minute,q,d in rows:
            if start<=minute<end and minute%60==0 and all(math.isfinite(x) for x in (q,d)) and q>=0 and abs(d)<=q:
                out.add(minute)
        return out
    a=valid(archive); l=valid(live)
    missing=[t for t in range(start,end,60) if t not in a|l]
    return {"expected":count,"archive":len(a),"live":len(l),"overlap":len(a&l),"missing":len(missing),"first_missing":missing[0] if missing else None,"research_complete":not missing,"signal_ready":False}
async def inspect(symbol,end,count=1260):
    args=[symbol,end-count*60,end]
    archive=await tracker._execute("SELECT minute,quote,delta FROM v99_okx_archive_minutes WHERE symbol=? AND minute>=? AND minute<?",args)
    live=await tracker._execute("SELECT minute,quote,delta FROM v99_delta_research WHERE source='okx' AND symbol=? AND minute>=? AND minute<?",args)
    if archive is None or live is None: return None
    return report(archive,live,end,count)
