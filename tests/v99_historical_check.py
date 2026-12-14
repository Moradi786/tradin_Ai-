import csv,io,urllib.request,zipfile,hashlib
from bisect import bisect_left,bisect_right
from v99_structure import aggregate,pivots,candidates
from v99_shadow import detect

def structural_entries(rows,events,frame):
    bars=aggregate(rows,frame*60)
    ends=[b[0]+frame*60 for b in bars]
    ps=pivots(bars,2)
    byside={s:[p for p in ps if p[2]==s] for s in (-1,1)}
    confirmed={s:[p[0] for p in byside[s]] for s in (-1,1)}
    for t,side,_,mode,aligned in events:
        k=bisect_left(ends,t)
        if k>=len(bars): continue
        n=bisect_right(confirmed[side],k)-1
        if n<0: continue
        level=byside[side][n][3]
        # One basis point beyond confirmed support/resistance, not a fixed risk distance.
        stop=level*(1-side*.0001)
        yield ends[k],side,stop,mode,aligned


def prefix(values):
    out=[0.]
    for x in values: out.append(out[-1]+x)
    return out

def features(rows,flow,btc,frame):
    q=prefix(x[0] for x in flow); d=prefix(x[1] for x in flow)
    bars=aggregate(rows,frame*60)
    ends=[b[0]+frame*60 for b in bars]
    def get(t,side):
        i=bisect_left(ends,t)
        if i<21 or i>=len(bars) or ends[i]!=t: return set()
        n=(t-rows[0][0])//60
        if n<max(240,21*frame): return set()
        v=q[n]-q[n-frame]; avg=(q[n-frame]-q[n-21*frame])/20
        delta=d[n]-d[n-frame]
        b=bars[i]; prev=bars[i-20:i]
        atr=sum(max(x[2]-x[3],abs(x[2]-bars[j-1][4]),abs(x[3]-bars[j-1][4])) for j,x in enumerate(prev,i-20))/20
        flags=set()
        if avg>0 and v>=1.5*avg: flags.add("volume")
        if v>0 and side*delta/v>=.10: flags.add("delta")
        if atr>0 and side*(b[4]-b[1])>=.5*atr: flags.add("atr")
        if side*(rows[n-1][4]/rows[n-240][1]-btc[n-1][4]/btc[n-240][1])>0: flags.add("btc")
        # Divergence proxy: new price extreme but weaker signed cumulative taker imbalance.
        old=bars[i-10:i-5]; recent=bars[i-5:i+1]
        a=d[n-6*frame]-d[n-11*frame]; c=d[n]-d[n-6*frame]
        if (side==1 and min(x[3] for x in recent)<min(x[3] for x in old) and c>a) or (side==-1 and max(x[2] for x in recent)>max(x[2] for x in old) and c<a): flags.add("divergence")
        if {"volume","delta"}<=flags: flags.add("flow")
        return flags
    return get


def main():
    total=0; mismatches=[]; counts={'G':0,'F':0}
    for symbol in ("BTCUSDT","ETHUSDT","SOLUSDT"):
        url=f"https://data.binance.vision/data/futures/um/monthly/klines/{symbol}/1m/{symbol}-1m-2025-11.zip"
        raw=urllib.request.urlopen(url,timeout=90).read()
        checksum=urllib.request.urlopen(url+".CHECKSUM",timeout=30).read().decode().split()[0]
        assert hashlib.sha256(raw).hexdigest()==checksum
        rows=[]; flow=[]
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for x in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))):
                if not x[0].isdigit(): continue
                rows.append((int(x[0])//1000,*map(float,x[1:5])))
                q=float(x[7]); flow.append((q,2*float(x[10])-q))
        assert all(b[0]-a[0]==60 for a,b in zip(rows,rows[1:]))
        pressure=features(rows,flow,rows,60)
        expected={}
        for t,side,stop,m,_ in structural_entries(rows,candidates(rows,15,60),60):
            if side!=-1 or m!="B": continue
            flags=pressure(t,side)
            for model,flag in (("F","flow"),("G","divergence")):
                if flag in flags: expected.setdefault(t,set()).add((model,round(stop,8)))
        for n in range(18000,len(rows)+1,60):
            t=rows[n-1][0]+60
            want=expected.get(t,set())
            got={(m,round(stop,8)) for m,_,_,stop in detect(rows[n-18000:n],flow[n-18000:n])}
            total+=len(want)
            for model,_ in got: counts[model]+=1
            if want!=got: mismatches.append((symbol,t,sorted(want),sorted(got)))
        print(symbol,"checked",flush=True)
    print("reference setups",total,"mismatches",mismatches,flush=True)
    print("Actual model counts",counts,flush=True)
    assert all(counts.values()),"Both models require positive historical cases"
    assert total>0,"No positive reference cases"
    assert not mismatches,"Entry parity failed"
if __name__=="__main__": main()
