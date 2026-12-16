from pathlib import Path
import pandas as pd, numpy as np,sys,pickle,sqlite3
from itertools import groupby
from instock_app.direction import contributions,classify,daily_outlook
pred=pd.read_csv('pred.csv').set_index(['code','day'])
assert pred.index.is_unique
res={}
for tag in ['signals','older']:
    data=pickle.load(open(tag+'.pkl','rb'))
    for code,days,a in data:
        for d,features in zip(days,a[:,1:]):
            if d<'2024':continue
            score=contributions(features,int(d[:4]))[0]
            res[code,d]=score
    del data
scores=np.array([res[idx] for idx in pred.index])
assert np.allclose(scores,pred.score)
assert np.array_equal([classify(s) for s in scores],pred.new)
print('Model scores verified',len(scores))
db=sqlite3.connect("file:../accuracy31/quotes.db?mode=ro",uri=True)
db.row_factory=sqlite3.Row
count=0
for code,group in groupby(db.execute("select * from daily order by code,day"),lambda r:r['code']):
    rows=list(map(dict,group))
    for i in range(20,len(rows),7):
        key=(int(code),rows[i]['day'])
        if key in res:
            assert daily_outlook(rows[:i+1]).direction==classify(res[key])
            count+=1
print("Raw OHLCV verified",count)
