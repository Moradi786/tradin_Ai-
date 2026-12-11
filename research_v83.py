"""Offline research only. One-minute continuous futures candles."""
from collections import defaultdict
from bisect import bisect_right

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

def signals(rows):
    five=aggregate(rows,300); fifteen=aggregate(rows,900)
    hour=aggregate(rows,3600); four=aggregate(rows,14400)
    ht=[b[0]+3600 for b in hour]; ft=[b[0]+14400 for b in four]
    ps=pivots(five); pi=0; known=[]; active=None; q=0
    for i,b in enumerate(five):
        end=b[0]+300
        while pi<len(ps) and ps[pi][0]<=i:
            known.append(ps[pi]); pi+=1
        known=[x for x in known if i-x[1]<=24]
        while q<len(fifteen) and fifteen[q][0]+900<=end:
            f=fifteen[q]; q+=1
            h=bisect_right(ht,f[0]); k=bisect_right(ft,f[0])
            if h<20 or k<50: continue
            up=sum(x[4] for x in four[k-20:k])/20>sum(x[4] for x in four[k-50:k])/50
            hi=max(x[2] for x in hour[h-20:h]); lo=min(x[3] for x in hour[h-20:h])
            side=-1 if f[2]>hi>f[4] else 1 if f[3]<lo<f[4] else 0
            if not side: continue
            origins=[x for x in known if x[2]==-side and five[x[0]][0]+300<=f[0] and i-x[1]<=24]
            if not origins: continue
            origin=origins[-1]; key=origin[3]
            stop=f[2] if side==-1 else f[3]
            aligned=(side==1)==up
            active=(side,key,stop,i,None,aligned)
            yield end,side,stop,"A",aligned
        if active:
            side,key,stop,start,broken,aligned=active
            if i-start>24 or (i>start and (b[2]>=stop if side==-1 else b[3]<=stop)):
                active=None; continue
            if broken is None and i>start and side*(five[i-1][4]-key)<=0 and side*(b[4]-key)>0:
                yield end,side,stop,"B",aligned
                active=(side,key,stop,start,i,aligned)
                # D: first subsequent minute reclaim of broken level with local stop.
                j=bisect_right(rows,(end-1,float("inf")))
                for n in range(j,min(j+15,len(rows))):
                    m=rows[n]
                    if (m[2]>=stop if side==-1 else m[3]<=stop): break
                    if n>=j+2 and side*(m[4]-key)>0 and side*(m[4]-rows[n-1][4])>0:
                        local=max(x[2] for x in rows[n-2:n+1]) if side==-1 else min(x[3] for x in rows[n-2:n+1])
                        yield m[0]+60,side,local,"D",aligned
                        break
            elif broken is not None and i>broken and (b[3]<=key if side==1 else b[2]>=key) and side*(b[4]-key)>0:
                yield end,side,stop,"C",aligned
                active=None

def evaluate(rows,events,mode,rr,aligned,start,end,cost=.002):
    times=[b[0] for b in rows]; returns=[]; next_i=0; equity=peak=1.; dd=0.
    for t,side,stop,kind,trend in sorted(events):
        if kind!=mode or trend!=aligned or not start<=t<end: continue
        i=bisect_right(times,t-1)
        if i<next_i or i+239>=len(rows) or times[i+239]>=end: continue
        entry=rows[i][1]; risk=side*(entry-stop)
        if not .003<=risk/entry<=.02 or cost*entry/risk>.5: continue
        target=entry+side*rr*risk
        for j in range(i,i+240):
            b=rows[j]
            if (b[3]<=stop if side==1 else b[2]>=stop):
                exit_price=min(stop,b[1]) if side==1 else max(stop,b[1]); break
            if (b[2]>=target if side==1 else b[3]<=target):
                exit_price=target; break
        else: exit_price=b[4]
        net=(side*(exit_price-entry)-cost*entry)/risk
        returns.append(net); next_i=j+1
        equity*=max(0,1+.01*net); peak=max(peak,equity); dd=max(dd,1-equity/peak)
    n=len(returns); loss=-sum(x for x in returns if x<0)
    return dict(trades=n,win_rate=sum(x>0 for x in returns)/n if n else None,
                net_R=sum(returns),mean_R=sum(returns)/n if n else None,
                profit_factor=sum(x for x in returns if x>0)/loss if loss else None,
                return_pct=100*(equity-1),drawdown_pct=100*dd)
