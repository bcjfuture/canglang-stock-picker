from replay import *
from collections import Counter
from math import isfinite
from instock_app.trend import valid_price
def run(path):
    rows=[]
    with path.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if not "2022-01-01"<=r["date"]<"2026-01-01": continue
            try:
                line=dict(code=path.stem,day=r["date"],o=float(r["open"]),h=float(r["high"]),l=float(r["low"]),c=float(r["close"]),vol=float(r["volume"]))
            except (TypeError,ValueError): continue
            if valid_price(line) and line["vol"]>0: rows.append(line)
    if not rows:return []
    rows.sort(key=lambda r:r['day'])
    assert len(rows)==len(set(r['day'] for r in rows))
    for i,r in enumerate(rows): r["prev"]=rows[i-1]['c'] if i else r["c"]
    return replay(rows)
if __name__=='__main__':
    start=time.time()
    files=sorted(Path('C:/InStockLocal/backtest_cache/daily_bars').glob('*.csv'))
    with ProcessPoolExecutor(6) as pool, open("older.csv","w",newline='') as f:
        w=csv.writer(f)
        w.writerow(['code','day','bars','close','prev','side','mixed','pattern','verified'])
        count=0
        for idx,rows in enumerate(pool.map(run,files,chunksize=4)):
            w.writerows(rows)
            count+=len(rows)
            if idx%200==0: print(idx,count,round(time.time()-start,1),flush=True)
        print("Done",count,round(time.time()-start,1),flush=True)
