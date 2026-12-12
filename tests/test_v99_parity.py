import unittest,random
from bisect import bisect_left
from v99_shadow import evaluate

# Frozen reference from research_v90.py, used by V97.
def staged(rows,i,side,stop,hold,funding,ft):
    entry=rows[i][1]; risk=side*(entry-stop)
    remaining=1.; gross=cost=fund=0.; stage=0
    levels=(2,3,5); sizes=(.5,.25,.25)
    def close(price,size):
        nonlocal gross,cost,remaining
        gross+=size*side*(price-entry)/risk
        cost+=size*(entry+price)/(2*risk)
        remaining-=size
    for j in range(i,i+hold):
        ts,o,h,l,c=rows[j]
        if j>i:
            k=bisect_left(ft,ts)
            if k<len(ft) and ft[k]==ts: fund+=remaining*side*funding[k][1]*o/risk
        adverse=l if side==1 else h
        favorable=h if side==1 else l
        if side*(adverse-stop)<=0:
            close(min(stop,o) if side==1 else max(stop,o),remaining)
            reason="SL"; break
        while stage<3 and side*(favorable-entry)>=levels[stage]*risk:
            close(entry+side*levels[stage]*risk,sizes[stage])
            stage+=1
            if stage==1: stop=entry
        if stage==3:
            reason="TP"; break
    else:
        close(rows[j][4],remaining); reason="TIMEOUT"
    return j,dict(exit_time=rows[j][0]+60,gross_R=gross,cost_unit_R=cost,funding_R=fund,reason=reason,stage=stage)


class Parity(unittest.TestCase):
    def test_short_paths(self):
        rng=random.Random(97)
        for _ in range(100):
            rows=[]; price=100
            for i in range(60):
                o=price; price=max(30,o+rng.uniform(-8,8))
                rows.append((i*60,o,max(o,price)+1,min(o,price)-1,price))
            funding=[(600,.0001),(1200,-.0002)]
            _,ref=staged(rows,0,-1,110,len(rows),funding,[x[0] for x in funding])
            got=evaluate(rows,110,dict(funding))
            self.assertEqual(got[0],ref["reason"])
            self.assertEqual(got[3],ref["stage"])
            self.assertAlmostEqual(got[2],ref["gross_R"]-.003*ref["cost_unit_R"]-ref["funding_R"])
