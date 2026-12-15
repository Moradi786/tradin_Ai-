import sys,json,datetime,math,time,urllib.error
import numpy as np
from v99_three_year import archive as source

from v100_candidates import candidates,SCENARIOS
from v100_oi_archive import load_day
def retry(fn,*args):
    for attempt in range(4):
        try: return fn(*args)
        except (OSError,urllib.error.URLError):
            if attempt==3: raise
            time.sleep(2**attempt)

def archive(*args):
    return retry(lambda:list(source(*args)))

def ts(s): return int(datetime.datetime.fromisoformat(s).replace(tzinfo=datetime.timezone.utc).timestamp())
START=ts("2022-01-01")
END=ts("2023-01-01")
def prepare(symbol):
    rows=[]; funding={}
    for month in ["2021-12"]+[f"2022-{m:02}" for m in range(1,13)]:
        for x in archive(symbol,"klines",month):
            if x[0].isdigit():
                q=float(x[7]); rows.append((int(x[0])//1000,*map(float,x[1:5]),q,2*float(x[10])-q))
        for x in archive(symbol,"fundingRate",month):
            if x[0].isdigit():
                t=int(x[0])//1000; v=float(x[2])
                if t in funding or not math.isfinite(v): raise ValueError("invalid funding")
                funding[t]=v
    for stamp,o,h,l,c,q,d in rows:
        if stamp%60 or not all(math.isfinite(x) for x in (o,h,l,c,q,d)) or not 0<l<=min(o,c)<=max(o,c)<=h or q<0 or abs(d)>q+1e-6:
            raise ValueError(f"invalid candle {symbol} {stamp}")
    if not rows or rows[0][0]>START-18000*60 or rows[-1][0]!=END-60 or any(b[0]-a[0]!=60 for a,b in zip(rows,rows[1:])): raise ValueError("price coverage")
    if any(t%60 for t in funding): raise ValueError("unaligned funding")
    ft=sorted(funding)
    if not ft or ft[0]>START or ft[-1]<END-28800 or any(b-a>28800 for a,b in zip(ft,ft[1:])): raise ValueError("funding coverage")
    from v99_shadow import detect
    signals={}; oi_cache={}; coverage=[0,0]
    for t in range(START,END-60,3600):
        n=(t-rows[0][0])//60; w=rows[n-18000:n]
        # Necessary F/G conditions from v99_shadow.detect, before expensive structure scans.
        v=sum(r[5] for r in w[-60:])
        avg=sum(r[5] for r in w[-1260:-60])/20
        f_possible=avg>0 and v>=1.5*avg and -sum(r[6] for r in w[-60:])/v>=.10
        g_possible=(max(r[2] for r in w[-360:])>max(r[2] for r in w[-660:-360])
                    and sum(r[6] for r in w[-360:])<sum(r[6] for r in w[-660:-360]))
        if not (f_possible or g_possible): continue
        if not detect([r[:5] for r in w],[r[5:] for r in w]): continue
        oi={}
        for stamp in (t-86400,t-1):
            day=datetime.datetime.fromtimestamp(stamp,datetime.timezone.utc).date().isoformat()
            if day not in oi_cache: oi_cache[day]=retry(load_day,symbol,day)
            oi.update(oi_cache[day])
        b,f,context=candidates(symbol,w,funding,oi)
        coverage[0]+=1; coverage[1]+=context["oi_change"] is not None
        signals[str(t+60)]=[b,f,context]
    offset=(START-169*3600-rows[0][0])//60
    np.savez_compressed(symbol+".npz",bars=np.asarray([r[1:5] for r in rows[offset:]],dtype=np.float64))
    with open(symbol+".json","w") as f: json.dump(dict(symbol=symbol,funding=funding,signals=signals,coverage=coverage),f,allow_nan=False)

if __name__=="__main__": prepare(sys.argv[1])
