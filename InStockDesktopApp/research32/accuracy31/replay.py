"""Reconstruct 3.1 daily diagnoses using OHLC data only up to each signal day."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby
import sqlite3, csv, sys, time
sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))
from instock_app.patterns import detect
from instock_app.outlook import diagnose


def replay(rows):
    result=[]
    for i,r in enumerate(rows):
        seq=rows[max(0,i-85):i+1]
        patterns=detect(seq,False)
        d=diagnose(seq,patterns,False)
        # Check the exact UI mode against the faster path across dates and codes.
        verified=int((i+int(r['code']))%97==0 or i==len(rows)-1)
        if verified:
            assert diagnose(seq,detect(seq,True),False)==d
        result.append((r['code'],r['day'],i+1,r['c'],r['prev'],d.direction,int(d.mixed),
                       int("形态向" in d.detail),verified))
    return result


if __name__=='__main__':
    start=time.time()
    con=sqlite3.connect("file:quotes.db?mode=ro",uri=True)
    con.row_factory=sqlite3.Row
    it=con.execute('SELECT code,day,o,h,l,c,vol,prev FROM daily ORDER BY code,day')
    groups=([dict(r) for r in records] for key,records in groupby(it,lambda r:r['code']))
    with ProcessPoolExecutor(6) as pool, open("signals.csv","w",newline='') as f:
        w=csv.writer(f)
        w.writerow(['code','day','bars','close','prev','side','mixed','pattern','verified'])
        count=0
        for idx,rows in enumerate(pool.map(replay,groups,chunksize=16)):
            w.writerows(rows)
            count+=len(rows)
            if idx%500==0:
                print(idx,count,round(time.time()-start,1),flush=True)
        print("Done",count,round(time.time()-start,1),flush=True)
