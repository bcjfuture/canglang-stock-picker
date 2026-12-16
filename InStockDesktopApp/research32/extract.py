from pathlib import Path
from itertools import groupby
from concurrent.futures import ProcessPoolExecutor
import csv,sqlite3,time,sys
sys.path.insert(0,'src')
from instock_app.direction import features,valid_price
from instock_app.patterns import detect

def extract(rows):
    out=[]
    if isinstance(rows,Path):
        file=rows
        rows=[]
        with file.open(encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if not "2022-01-01"<=r["date"]<"2026-01-01": continue
                try:
                    bar=dict(code=file.stem,day=r["date"],o=float(r["open"]),h=float(r["high"]),l=float(r["low"]),c=float(r["close"]),vol=float(r["volume"]))
                except (TypeError,ValueError):continue
                if valid_price(bar) and bar["vol"]>0: rows.append(bar)
        rows.sort(key=lambda r:r["day"])
    for i in range(20,len(rows)):
        f=features(rows[i-20:i+1])
        if f is not None:
            out.append((rows[i]['code'],rows[i]['day'],rows[i]['c'],*f))
    return out

if __name__=="__main__":
    import numpy as np
    start=time.time()
    db=sqlite3.connect("file:../accuracy31/quotes.db?mode=ro",uri=True)
    db.row_factory=sqlite3.Row
    cur=db.execute('SELECT code,day,o,h,l,c,vol FROM daily ORDER BY code,day')
    groups=([dict(r) for r in group] for k,group in groupby(cur,lambda r:r['code']))
    files=sorted(Path("C:/InStockLocal/backtest_cache/daily_bars").glob("*.csv"))
    with ProcessPoolExecutor(6) as pool:
        for name,items in [("signals",groups),("older",files)]:
            data=[]
            for block in pool.map(extract,items,chunksize=6):
                if block:
                    a=np.array([row[2:] for row in block],dtype=float)
                    data.append((int(block[0][0]),[row[1] for row in block],a))
            import pickle
            with open(name+".pkl","wb") as f:pickle.dump(data,f)
            print(name,len(data),round(time.time()-start,2),flush=True)
