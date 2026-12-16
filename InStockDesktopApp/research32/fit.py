"""Daily 5-session research, expanding annual validation. Run with the matching 3.1 replay."""
from pathlib import Path
import pandas as pd, numpy as np, pickle,sys
sys.path.insert(0,'src')
from instock_app.direction import NAMES
cal=pd.read_csv('../accuracy31/calendar.csv').date
dates=pd.Series(np.arange(len(cal)),index=cal)
def load(which):
    data=pickle.load(open(which+'.pkl','rb'))
    frame=pd.DataFrame(np.vstack([x[2] for x in data]),columns=['c',*NAMES])
    frame['code']=np.concatenate([np.full(len(x[1]),x[0]) for x in data])
    frame['day']=[d for x in data for d in x[1]]
    old=pd.read_csv('../accuracy31/'+which+'.csv')
    old['date']=old.day.map(dates)
    old['ratio']=old.close/old.prev
    g=old.groupby('code',sort=False)
    y=1
    for j in range(1,6): y=y*g.ratio.shift(-j)
    old['actual']=np.sign((y-1).round(10))
    old['last']=g.day.shift(-5)
    sample=old[g.date.shift(-5)-old.date==5]
    t=frame.merge(sample,on=['code','day'],validate='1:1')
    assert np.allclose(t.c,t.close)
    return t
def fit(x,y):
    center=x.mean(axis=0)
    spread=x.std(axis=0)
    z=np.clip((x-center)/spread,-4,4)
    # Balance up/down observations, keep flat observations in the test, never use them as up/down training labels.
    z=np.column_stack((z,np.ones(len(z))))
    b=np.zeros(z.shape[1])
    w=np.where(y==1,.5/(y==1).sum(),.5/(y==0).sum())
    reg=np.eye(len(b))*.01
    reg[-1,-1]=0
    for _ in range(6):
        p=1/(1+np.exp(-z@b))
        gradient=z.T@(w*(p-y))+reg@b
        hessian=z.T@(z*(w*p*(1-p))[:,None])+reg
        b-=np.linalg.solve(hessian,gradient)
    return center,spread,b

def main():
    frame=pd.concat([load('older'),load('signals')],ignore_index=True)
    results=[];models={};examples=[]
    for year in (2024,2025,2026):
        train=frame[(frame['last']<str(year))&(frame.actual!=0)]
        valid=frame[frame.day.str.startswith(str(year))].copy()
        assert train['last'].max()<valid.day.min()
        center,spread,b=fit(train[list(NAMES)].values,(train.actual>0).astype(float).values)
        models[year]=(train['last'].max(),center.tolist(),spread.tolist(),b.tolist())
        print(year,len(train),len(valid),train['last'].max(),b.round(3),flush=True)
        z=np.clip((valid[list(NAMES)].values-center)/spread,-4,4)
        valid['score']=z@b[:-1]+b[-1]
        valid['model']=np.sign(valid.score)
        valid['new']=np.where(valid.score.abs()>=.10,valid.model,0)
        valid['unchanged']=np.where(valid.new!=0,valid.side,0)
        valid['flip']=-valid.side
        examples.append(valid[['day','code','score','side','new','actual','last']])
        for method in ('side','flip','model','new','unchanged'):
            m=valid[valid[method]!=0]
            for sign in (1,-1,0):
                group=m[m[method]==sign] if sign else m
                results.append([year,method,sign,len(valid),len(group),len(group)/len(valid),
                                (group[method]==group.actual).mean(),(group.actual==sign).mean() if sign else None,
                                (group[method]==group.actual).sum(),group.day.min(),group.day.max(),group.code.nunique()])
    pd.concat(examples).to_csv('pred.csv',index=False)
    df=pd.DataFrame(results,columns=['year','method','side','total','n','fraction','acc','baseline','hits','first','last','stocks'])
    df.to_csv('perf.csv',index=False)
    print(df.pivot(index=['year','method'],columns='side',values='acc').round(4))
    print(df[(df.method=='new')&(df.side==0)])
    Path('src/instock_app/direction_weights.py').write_text('"""Annual fits using only five-day labels settled before January 1 of the model year."""\nMODELS = '+repr(models)+'\n',encoding='utf8')
if __name__=='__main__':main()
