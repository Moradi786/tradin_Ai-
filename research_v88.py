"""Offline structural hypothesis, not a proof of causal market structure."""
from bisect import bisect_right,bisect_left
from research_v83 import aggregate,pivots,signals
from research_v85 import improved
from research_v86 import load,stamp
from research_v87 import replay,summarize
import json,sys

def structural(rows):
    five=aggregate(rows,300); fifteen=aggregate(rows,900)
    hour=aggregate(rows,3600); four=aggregate(rows,14400)
    hp=pivots(hour,2); fp=pivots(five,2)
    ht=[b[0]+3600 for b in hour]; ft=[b[0]+14400 for b in four]
    times=[b[0] for b in rows]
    active=None; q=0; hpos=0; fpos=0; levels=[]; origins=[]
    for i,b in enumerate(five):
        end=b[0]+300
        while fpos<len(fp) and fp[fpos][0]<=i:
            origins.append(fp[fpos]); fpos+=1
        origins=[p for p in origins if i-p[1]<=36]
        while q<len(fifteen) and fifteen[q][0]+900<=end:
            f=fifteen[q]; q+=1
            h=bisect_right(ht,f[0]); k=bisect_right(ft,f[0])
            while hpos<len(hp) and hp[hpos][0]<h:
                levels.append(hp[hpos]); hpos+=1
            levels=[p for p in levels if h-p[1]<=72]
            if k<50: continue
            candidates=[]
            for confirm,idx,side,level in levels:
                if not (f[2]>level>f[4] if side==-1 else f[3]<level<f[4]): continue
                # A second historical touch, distinct from the original pivot.
                past=hour[idx+2:h]
                touches=[x for x in past if abs((x[2] if side==-1 else x[3])-level)/level<=.002 and side*(x[4]-level)>0]
                if not touches: continue
                if any(side*(x[4]-level)<0 for x in past): continue
                candidates.append((idx,side,level))
            if not candidates: continue
            _,side,level=max(candidates)
            eligible=[]
            for confirm,idx,d,key in origins:
                if d!=-side or five[confirm][0]+300>f[0]: continue
                leg=five[idx+1:i+1]
                if not leg: continue
                if any((x[3]<key if side==-1 else x[2]>key) for x in leg): continue
                # The impulse from the pivot must reach the swept level.
                if not any((x[2]>level if side==-1 else x[3]<level) for x in leg): continue
                eligible.append((idx,key))
            if not eligible: continue
            _,key=max(eligible)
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
            yield end,side,stop,"B",aligned
            active=(side,key,stop,start,i,aligned)
            j=bisect_left(times,end)
            for n in range(j,min(j+15,len(rows))):
                m=rows[n]
                if m[2]>=stop if side==-1 else m[3]<=stop: break
                if n>=j+2 and side*(m[4]-key)>0 and side*(m[4]-rows[n-1][4])>0:
                    local=max(x[2] for x in rows[n-2:n+1]) if side==-1 else min(x[3] for x in rows[n-2:n+1])
                    yield m[0]+60,side,local,"D",aligned
                    break
        elif broken is not None and i>broken and (b[3]<=key if side==1 else b[2]>=key) and side*(b[4]-key)>0:
            yield end,side,stop,"C",aligned
            active=None

def main(symbol):
    rows,funding=load(symbol); report=[]
    for version,events in (("baseline",sorted(signals(rows))),("improved",sorted(improved(rows))),("structural",sorted(structural(rows)))):
        for mode in "ABCD":
            for aligned in (True,False):
                for side in (1,-1):
                    ev=[e for e in events if e[1]==side and e[3]==mode and e[4]==aligned]
                    for rr in (2,3,5):
                        for hours in (4,24):
                            for year in (2023,2024,2025):
                                trades=replay(rows,ev,funding,rr,hours,stamp(year,11),stamp(year+1,11))
                                report.append(dict(symbol=symbol,version=version,mode=mode,aligned=aligned,side=side,rr=rr,hours=hours,year=year,metrics=summarize(trades)))
    with open(f"v88-{symbol}.json","w") as f: json.dump({"exploratory_only":True,"results":report},f)
if __name__=="__main__": main(sys.argv[1])
