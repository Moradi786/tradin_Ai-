"""Retain closed minute trades independently of symbol activity."""
from collections import defaultdict
class MinuteBuffer:
    def __init__(self,minutes=10,limit=12000):
        self.minutes=minutes
        self.limit=limit
        self.rows=defaultdict(dict)
        self.bad=set()
    def add(self,row):
        minute=int(row[0])//60000*60
        for t in list(self.rows):
            if t<minute-self.minutes*60: del self.rows[t]
        self.bad={t for t in self.bad if t>=minute-self.minutes*60}
        if self.rows and minute<max(self.rows)-self.minutes*60: return
        if minute in self.bad: return
        bucket=self.rows[minute]
        ident=row[4]
        if ident in bucket:
            if bucket[ident]!=row:
                self.bad.add(minute)
                bucket.clear()
            return
        if len(bucket)>=self.limit:
            self.bad.add(minute)
            bucket.clear()
            return
        bucket[ident]=row
    def get(self,minute):
        return list(self.rows.get(minute,{}).values()) if minute not in self.bad else []
