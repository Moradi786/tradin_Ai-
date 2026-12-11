"""Experimental variants; no live orders or alerts."""
from bisect import bisect_left,bisect_right
from research_v83 import aggregate,pivots,signals
from research_v84 import outcomes,metrics,eligible
from run_v83 import download,stamp
import json

def improved(rows):
    five=aggregate(rows,300); fifteen=aggregate(rows,900)
    hour=aggregate(rows,3600); four=aggregate(rows,14400)
    ht=[x[0]+3600 for x in hour]; ft=[x[0]+14400 for x in four]
    times=[x[0] for x in rows]
    ps=pivots(five,2); known=[]; p=q=0; active=None
    for i,b in enumerate(five):
        end=b[0]+300
        while p<len(ps) and ps[p][0]<=i:
            known.append(ps[p]); p+=1
        known=[x for x in known if i-x[1]<=36]
        while q<len(fifteen) and fifteen[q][0]+900<=end:
            f=fifteen[q]; q+=1
            h=bisect_right(ht,f[0]); k=bisect_right(ft,f[0])
            if h<20 or k<50: continue
            hi=max(x[2] for x in hour[h-20:h]); lo=min(x[3] for x in hour[h-20:h])
            side=-1 if f[2]>hi>f[4] else 1 if f[3]<lo<f[4] else 0
            if not side or f[2]<=f[3]: continue
            # Rejection must close in the favorable half of the sweep candle.
            if side*(f[4]-(f[2]+f[3])/2)<0: continue
            origins=[x for x in known if x[2]==-side and five[x[0]][0]+300<=f[0]]
            if not origins: continue
            origin=origins[-1]; key=origin[3]
            # Require the origin to remain intact until the sweep starts.
            leg=[x for x in five[origin[1]+1:i+1] if x[0]<f[0]]
            if any((x[3]<key if side==-1 else x[2]>key) for x in leg): continue
            stop=f[2] if side==-1 else f[3]
            up=sum(x[4] for x in four[k-20:k])/20>sum(x[4] for x in four[k-50:k])/50
            aligned=(side==1)==up
            active=(side,key,stop,i,None,aligned)
            yield end,side,stop,"A",aligned
        if active is None: continue
        side,key,stop,start,broken,aligned=active
        if i-start>24 or (i>start and (b[2]>=stop if side==-1 else b[3]<=stop)):
            active=None; continue
        if broken is None and i>start and side*(five[i-1][4]-key)<=0<side*(b[4]-key):
            if side*(b[4]-b[1])<.5*(b[2]-b[3]): continue
            yield end,side,stop,"B",aligned
            active=(side,key,stop,start,i,aligned)
            j=bisect_left(times,end)
            for n in range(j+2,min(j+20,len(rows))):
                if any((x[2]>=stop if side==-1 else x[3]<=stop) for x in rows[j:n+1]): break
                m=rows[n]; prev=rows[n-2:n]
                if side*(m[4]-key)>0 and (m[4]>max(x[2] for x in prev) if side==1 else m[4]<min(x[3] for x in prev)):
                    local=min(x[3] for x in rows[n-2:n+1]) if side==1 else max(x[2] for x in rows[n-2:n+1])
                    yield m[0]+60,side,local,"D",aligned
                    break
        elif broken is not None and i>broken and (b[3]<=key if side==1 else b[2]>=key) and side*(b[4]-key)>0 and side*(b[4]-b[1])>0:
            local=min(b[3],five[i-1][3]) if side==1 else max(b[2],five[i-1][2])
            yield end,side,local,"C",aligned
            active=None

def main():
    report=[]
    for symbol in ("BTCUSDT","ETHUSDT","SOLUSDT","BCHUSDT"):
        rows=download(symbol)
        for version,events in (("baseline",sorted(signals(rows))),("improved",sorted(improved(rows)))):
            for mode in "ABCD":
                for rr in (2,3,5):
                    for aligned in (True,False):
                        for side in (1,-1):
                            ev=[e for e in events if e[1]==side]
                            trades=outcomes(rows,ev,rr,.002,.003,.02,mode,aligned,stamp(2025,11),stamp(2026,11))
                            report.append(dict(symbol=symbol,version=version,mode=mode,rr=rr,aligned=aligned,side=side,**metrics(trades)))
    with open("v85_results.json","w") as f: json.dump({"exploratory_only":True,"results":report},f,indent=2)
    print("Exploratory configurations:",len(report))
if __name__=="__main__": main()
