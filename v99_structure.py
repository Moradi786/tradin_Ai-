from collections import defaultdict
from bisect import bisect_left,bisect_right
def aggregate(rows, seconds):
    groups=defaultdict(list)
    for b in rows:
        groups[b[0]//seconds*seconds].append(b)
    return [(t,g[0][1],max(b[2] for b in g),min(b[3] for b in g),g[-1][4])
            for t,g in groups.items() if len(g)==seconds//60]

def pivots(rows,p=3):
    out=[]
    for i in range(p,len(rows)-p):
        b=rows[i]; others=rows[i-p:i]+rows[i+1:i+p+1]
        if all(b[2]>x[2] for x in others): out.append((i+p,i,-1,b[2]))
        if all(b[3]<x[3] for x in others): out.append((i+p,i,1,b[3]))
    return out


def candidates(rows,sweep_minutes,frame):
    bars=aggregate(rows,frame*60)
    sweeps=aggregate(rows,sweep_minutes*60)
    higher=aggregate(rows,sweep_minutes*240)
    trend=aggregate(rows,14400)
    ends=[b[0]+frame*60 for b in bars]
    ht=[b[0]+sweep_minutes*240 for b in higher]
    tt=[b[0]+14400 for b in trend]
    ps=pivots(bars,2)
    hp=pivots(higher,2)
    for f in sweeps:
        start=f[0]; end=start+sweep_minutes*60
        h=bisect_right(ht,start); k=bisect_right(tt,start)
        if h<20 or k<50: continue
        q=bisect_right(hp,(h-1,float("inf")))
        known=[p for p in hp[max(0,q-100):q] if h-p[1]<=72]
        def levels(d):
            out=[]
            for _,idx,_,price in [p for p in known if p[2]==d]:
                if not any(p[2]==d and p[1]<idx and abs(p[3]/price-1)<=.002 for p in known): continue
                if any(d*(b[4]-price)<0 for b in higher[idx+1:h]): continue
                out.append(price)
            return out
        highs=[x for x in levels(-1) if f[2]>x>f[4]]
        lows=[x for x in levels(1) if f[3]<x<f[4]]
        hi=max(highs,default=float("inf")); lo=min(lows,default=-float("inf"))
        short=f[2]>hi>f[4]; long=f[3]<lo<f[4]
        if short==long: continue
        side=1 if long else -1
        if side*(f[4]-(f[2]+f[3])/2)<=0: continue
        i=bisect_left(ends,end); before=bisect_right(ends,start)-1
        # Confirmed origin must precede sweep; its leg must remain intact.
        pidx=bisect_right(ps,(before,float("inf")))
        origins=[]
        for confirm,idx,d,key in reversed(ps[max(0,pidx-80):pidx]):
            if d!=-side or before-idx>36: continue
            leg=bars[idx+1:bisect_right(ends,end)]
            if not leg: continue
            if any(x[3]<key if side==-1 else x[2]>key for x in leg): continue
            if not any(x[2]>hi if side==-1 else x[3]<lo for x in leg): continue
            origins.append(key); break
        if not origins or i>=len(bars): continue
        if side*(bars[i][4]-(lo if side==1 else hi))<=0: continue
        key=origins[0]; extreme=f[3] if side==1 else f[2]
        aligned=(side==1)==(sum(x[4] for x in trend[k-20:k])/20>sum(x[4] for x in trend[k-50:k])/50)
        yield ends[i],side,extreme,"A",aligned
        broken=None; gap=None; retested=False; micro=None
        for j in range(i+1,min(len(bars),i+max(12,4*sweep_minutes//frame))):
            b=bars[j]
            if (b[3]<=extreme if side==1 else b[2]>=extreme): break
            if broken is None:
                if side*(bars[j-1][4]-key)<=0<side*(b[4]-key) and side*(b[4]-b[1])>=.5*(b[2]-b[3]):
                    broken=j
                    yield ends[j],side,extreme,"B",aligned
                else: continue
            if gap is None and j>=2 and j<=broken+3:
                a=bars[j-2]
                if side==1 and b[3]>a[2]: gap=(a[2],b[3],j)
                if side==-1 and b[2]<a[3]: gap=(b[2],a[3],j)
            if j>broken and not retested and (b[3]<=key if side==1 else b[2]>=key) and side*(b[4]-key)>0 and side*(b[4]-b[1])>0:
                retested=True
                yield ends[j],side,extreme,"C",aligned
            if j>broken and micro is None:
                q=bisect_right(ps,(j,float("inf")))
                known=[p for p in ps[max(0,q-30):q] if p[1]>=broken]
                highs=[p for p in known if p[2]==-1]; lows=[p for p in known if p[2]==1]
                if len(highs)>=2 and len(lows)>=2:
                    if side*(highs[-1][3]-highs[-2][3])>0 and side*(lows[-1][3]-lows[-2][3])>0:
                        level=highs[-1][3] if side==1 else lows[-1][3]
                        if side*(bars[j-1][4]-level)<=0<side*(b[4]-level):
                            micro=j
                            yield ends[j],side,extreme,"D",aligned
            if gap:
                low,high,g=gap
                if j>g:
                    if (b[4]<low if side==1 else b[4]>high): gap=None
                    elif b[3]<=high and b[2]>=low and side*(b[4]-(high if side==1 else low))>0:
                        yield ends[j],side,extreme,"E",aligned
                        gap=None

