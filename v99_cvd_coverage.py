"""Read-only coverage audit: never promotes research samples to certified CVD."""
import math

def coverage(rows,end,count=1260):
    start=end-count*60
    valid={}
    for minute,quote,delta,certified in rows:
        if start<=minute<end and minute%60==0 and math.isfinite(quote) and math.isfinite(delta) and quote>=0 and abs(delta)<=quote:
            if minute in valid:
                valid[minute]=False
            else:
                valid[minute]=certified==1
    return {"expected":count,"observed":len(valid),"certified":sum(valid.values()),"missing":count-len(valid),"ready":len(valid)==count and all(valid.values())}
