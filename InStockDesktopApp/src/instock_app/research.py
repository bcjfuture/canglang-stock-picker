"""Point-in-time signal archive, trade checks and walk-forward ranking. No broker API."""
import csv
import math
import json
import statistics as st
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from .settings import STRATEGIES

CACHE = Path(r"C:\InStockLocal\backtest_cache")
DEFAULTS = dict(capital=100000, weight=20, industry=40, hold=5, stop=8, take=15,
                commission=3, minimum=5, tax=5, slip=5)
LABELS = dict(capital="本金（元）", weight="单股上限 %", industry="行业上限 %", hold="持有交易日",
              stop="止损 %", take="止盈 %", commission="单边佣金 ‱", minimum="最低佣金 元",
              tax="卖出税 ‱", slip="单边滑点 ‱")
def config(values):
    c = {k:float(values.get(k,v)) for k,v in DEFAULTS.items()}
    for k,v in c.items():
        hi = {'capital':1e10,'hold':250,'minimum':10000,'take':1000}.get(k,100)
        if not math.isfinite(v) or not 0 <= v <= hi or (k in ('capital','weight','industry','hold') and v<=0):
            raise ValueError(LABELS[k]+' 超出范围')
    if not c['hold'].is_integer() or c['hold']<2 or c['capital']<1000:
        raise ValueError('本金至少 1000，持有天数为 2～250 的整数')
    c['hold']=int(c['hold'])
    return c

def settings(root):
    path=root/'simulation-settings.json'
    return config(json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {})

def fee(c, amount, sell=False):
    return max(c['minimum'],amount*c['commission']/10000)+(amount*c['tax']/10000 if sell else 0)

def period_return(a,b,c,mark=False):
    # Equal notional per signal. Minimum commission uses the configured position budget.
    cost=c['capital']*c['weight']/100
    r=b/a/(1+c['slip']/10000)
    out=cost*r*(1 if mark else 1-c['slip']/10000)
    return (out-(0 if mark else fee(c,out,True)))/(cost+fee(c,cost))-1

def num(x, fallback=0.):
    try:
        v=float(x)
        return v if math.isfinite(v) else fallback
    except (ValueError,TypeError):
        return fallback

def check(code,bar,previous,buy=True,field=None):
    if not bar or num(bar.get('volume',1))<=0:
        return '停牌或缺行情'
    p=num(bar.get(field or ('open' if buy else 'close')))
    if p<=0:return '价格无效'
    previous=num(bar.get('prev')) or previous
    if previous<=0:return '缺前收盘'
    rate=30 if code.startswith(('4','8','92')) else 20 if code.startswith(('30','68')) else 10
    # Conservative proxy with daily bars, no order queue data.
    bound=float((Decimal(str(previous))*Decimal(100+(rate if buy else -rate))/100).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))
    if buy and p>=bound:return '疑似涨停未买'
    if not buy and p<=bound:return '疑似跌停待卖'
    return ''

def archive_ok(s,day,next_day,filename=''):
    try:
        t=datetime.fromisoformat(s['generated_at'].replace('T',' '))
        start=datetime.fromisoformat(day+' 15:00:00')
        end=datetime.fromisoformat(next_day+' 09:30:00') if next_day else datetime.now()
        if filename:
            saved=datetime.strptime(filename[:15],'%Y%m%d-%H%M%S')
            if not start<=saved<end:return False
        return start<=t<end and not s.get('reconstructed') and s.get('trade_date')==day
    except (TypeError,KeyError,ValueError,AttributeError):
        return False

def clean(rows):
    result=[]; seen=set()
    for row in sorted(rows,key=lambda r:num(r.get('rank'),999)):
        code=str(row.get('code','')).strip().zfill(6)
        if len(code)!=6 or not code.isdigit() or code in seen:continue
        seen.add(code)
        result.append(dict(row,code=code,rank=len(result)+1))
    return result

def candidate(rows):
    # Frozen rule: only features already present in the signal snapshot.
    def score(r):
        base=1-(r['rank']-1)/max(len(rows)-1,1)
        probability=max(0,min(1,(num(r.get('win_probability'),.5)-.4)*5))
        quality=max(0,min(1,num(r.get('roe'),10)/20))
        heat=max(0,min(1,(num(r.get('change_pct'))-3)/6))
        return round(100*(.5*base+.3*probability+.2*quality-.2*heat),3)
    scored=sorted([dict(r,trial_score=score(r)) for r in rows],key=lambda r:(bool(r.get('news_hard_risk')),-r['trial_score'],r['rank']))
    head=[]; counts={}
    for r in scored:
        sector=r.get('industry') or r['code']
        if counts.get(sector,0)>=2 or r.get('news_hard_risk'):continue
        head.append(r);counts[sector]=counts.get(sector,0)+1
        if len(head)==5:break
    return head+[r for r in scored if r not in head]

def gate(records):
    # Non-overlapping, completed five-day cohorts. No tuning on upcoming signals.
    usable=[]; until=''
    for r in records:
        if r['day']<until or r.get('delta') is None:continue
        usable.append(r);until=r['end']
    usable=usable[-40:]
    n=len(usable); mid=n//2
    avg=st.mean(r['delta'] for r in usable) if n else None
    passed=bool(n>=12 and avg>.001 and sum(r['delta']>0 for r in usable)>n/2 and
                all(st.mean(r['delta'] for r in part)>0 for part in (usable[:mid],usable[mid:])) and
                st.mean(r['win_delta'] for r in usable)>=0)
    return dict(n=n,advantage=avg,enabled=passed,reason='验证通过' if passed else ('样本不足' if n<12 else '未稳定改善'))

def apply_order(result,report,spec):
    rows=clean(result['rows'])
    for r in rows:r['original_rank']=r['rank']
    key=spec.key
    info=report.get('strategies',{}).get(key,{})
    decision=info.get('gate',{})
    eligible=(bool(report.get('asof')) and 0 <= (datetime.fromisoformat(result['trade_date'])-datetime.fromisoformat(report['asof'])).days <= 10 and
              info.get('version')==version(result) and decision.get('enabled') and len(rows)>5)
    proposed=candidate(rows)
    if eligible and (max(sum((v.get('industry') or v['code'])==(r.get('industry') or r['code']) for v in proposed[:5]) for r in proposed[:5])>2 or any(r.get('news_hard_risk') for r in proposed[:5])):
        eligible=False
    order=proposed[:5]+[r for r in rows if r['code'] not in {x['code'] for x in proposed[:5]}] if eligible else rows
    for i,r in enumerate(order,1):
        r['rank']=i;r['head_reranked']=bool(eligible and i!=r['original_rank'])
    result['rows']=order
    result['source_summary'].update(rank_policy='验证排序' if eligible else '原榜顺序',
                                    rank_gate=decision,rank_asof=report.get('asof'),head_rerank_enabled=bool(eligible))
    sheets=result.get('all_sheets',{})
    bycode={str(r.get('代码','')).zfill(6):r for r in sheets.get(spec.top_sheet,[])}
    if order and all(r['code'] in bycode for r in order):
        sheets[spec.top_sheet]=[dict(bycode[r['code']],排名=r['rank'],原策略排名=r['original_rank'],头部重排=r['head_reranked']) for r in order]

def version(s):
    m=s.get('source_summary',{})
    return '/'.join(str(m.get(k) or '未标记') for k in ('selection_version','head_rerank_version'))

def load_history(root,days):
    nxt=dict(zip(days,days[1:]+[None]))
    data={}; skipped={}
    for key in STRATEGIES:
        book={};invalid=0
        for f in sorted((root/'store'/'history'/key).glob('*.json')):
            try:
                s=json.loads(f.read_text(encoding='utf-8-sig'))
                d=s['trade_date']
                if d not in nxt or not archive_ok(s,d,nxt[d],f.stem) or s.get('strategy')!=key:
                    invalid+=1;continue
                rows=clean(s['rows'])
                if len(rows)!=len(s['rows']):invalid+=1;continue
                # Old duplicates cannot identify a true baseline. Use the published order.
                ranks=[r.get('original_rank') for r in rows]
                valid=set(ranks)==set(range(1,len(rows)+1))
                if not valid:
                    for r in rows:r['original_rank']=r['rank']
                book[d]=(rows,version(s),not valid)
            except (OSError,ValueError,KeyError,TypeError):invalid+=1
        data[key]=book;skipped[key]=invalid
    return data,skipped

def read_csv(path,start):
    if not path.exists():return {}
    with path.open(encoding='utf-8-sig') as f:
        return {r['date']:{k:num(r.get(k)) for k in ('open','close','volume')} for r in csv.DictReader(f) if r['date']>=start}

def ic(pairs):
    def ranks(a):
        seq=sorted(a)
        return [(seq.index(x)+len(seq)-1-seq[::-1].index(x))/2 for x in a]
    if len(pairs)<3:return None
    a,b=map(ranks,zip(*pairs))
    return st.correlation(a,b) if len(set(a))>1 and len(set(b))>1 else None

def cohort(rows,days,i,h,bars,index,c):
    d,entry,end=days[i],days[i+1],days[i+h]
    returns={}; skipped=0; pending=0
    for r in rows:
        code=r['code'];hist=bars[code];a=hist.get(entry);b=hist.get(end)
        if check(code,a,hist.get(d,{}).get('close',0)):
            skipped+=1;continue
        if check(code,b,hist.get(days[i+h-1],{}).get('close',0),False):
            pending+=1;continue
        returns[code]=period_return(a['open'],b['close'],c)
    def bucket(group):
        x=[returns[r['code']] for r in group if r['code'] in returns]
        return st.mean(x) if x else None
    base=[dict(r,rank=r['original_rank']) for r in sorted(rows,key=lambda r:r['original_rank'])]
    test=candidate(base)[:5]; original=base[:5]
    ok=len(base)>5 and all(r['code'] in returns for r in original+test)
    top=bucket(rows[:5]);tail=bucket(rows[5:])
    benchmark=index[end]['close']/index[entry]['open']-1
    return dict(day=d,end=end,top=top,tail=tail,one=bucket(rows[:1]),three=bucket(rows[:3]),ten=bucket(rows[:10]),
                entire=bucket(rows),benchmark=benchmark,available=len(returns),skipped=skipped,pending=pending,
                spread=top-tail if top is not None and tail is not None else None,
                ic=ic([(-r['rank'],returns[r['code']]) for r in rows if r['code'] in returns]),
                delta=bucket(test)-bucket(original) if ok else None,
                win_delta=sum((returns[t['code']]>0)-(returns[b['code']]>0) for t,b in zip(test,original))/5 if ok else None)

def simulate(days,book,bars,c):
    """Replay one cash account. No same-day sale proceeds fund the opening auction."""
    cash=c['capital']; peak=cash; positions={}; ledger=[]; curve=[]; stale=set()
    def log(d,action,r,price=0,qty=0,cost=0,why='',pnl=None):
        ledger.append(dict(day=d,action=action,code=r['code'],name=r.get('name',''),price=price,qty=qty,
                           fee=cost,reason=why,pnl=pnl,cash=cash))
    for i,d in enumerate(days):
        prev=days[i-1] if i else None
        equity=cash+sum(p['mark']*p['qty'] for p in positions.values())
        # Only yesterday's signals may enter today. Do not re-buy a position due to exit today.
        for r in book.get(prev,([],))[0][:5]:
            code=r['code']; sector=r.get('industry') or '其他'
            if code in positions:continue
            if len(positions)>=5:
                log(d,'未买',r,why='已满五席');continue
            hist=bars[code];a=hist.get(d)
            reason=check(code,a,hist.get(prev,{}).get('close',0))
            if reason:
                log(d,'未买',r,why=reason);continue
            px=a['open']*(1+c['slip']/10000)
            used=sum(p['mark']*p['qty'] for p in positions.values() if p['industry']==sector)
            budget=min(cash,equity*c['weight']/100,equity*c['industry']/100-used)
            qty=int(budget/px/100)*100
            while qty>0 and qty*px+fee(c,qty*px)>budget:qty-=100
            if qty<(200 if code.startswith('68') else 100):
                log(d,'未买',r,why='现金、仓位或整手限制');continue
            charge=fee(c,qty*px);total=qty*px+charge;cash-=total
            positions[code]=dict(code=code,name=r.get('name',''),industry=sector,day=d,index=i,
                                 price=px,qty=qty,mark=px,total=total,pending='')
            log(d,'买入',r,px,qty,charge,'前日榜单第 '+str(r['rank'])+' 名')
        stale=set()
        for code,p in list(positions.items()):
            hist=bars[code];a=hist.get(d)
            if a and a['close']>0 and a['volume']>0:p['mark']=a['close']
            else:stale.add(code)
            pnl=p['mark']*p['qty']/p['total']-1
            # Exit when the fixed term is reached or on the day after a closing risk signal.
            if i>p['index'] and (p['pending'] or i-p['index']+1>=c['hold']):
                why=p['pending'] or '到期'
                reason=check(code,a,hist.get(prev,{}).get('close',0),False)
                if reason:
                    p['pending']=why;log(d,'待卖',p,why=why+' · '+reason);continue
                px=p['mark']*(1-c['slip']/10000);amount=px*p['qty'];charge=fee(c,amount,True)
                cash+=amount-charge
                log(d,'卖出',p,px,p['qty'],charge,why,amount-charge-p['total'])
                del positions[code];continue
            if c['stop'] and pnl<=-c['stop']/100:p['pending']='止损'
            elif c['take'] and pnl>=c['take']/100:p['pending']='止盈'
        value=cash+sum(p['mark']*p['qty'] for p in positions.values())
        peak=max(value,peak)
        curve.append(dict(day=d,value=value,drawdown=value/peak-1,cash=cash,stale=len(stale)))
    for p in positions.values():
        p['state']=('缺价沿用前值 ' if p['code'] in stale else '')+(p['pending'] or '持有')
        p['pnl']=p['qty']*p['mark']-p['total']
    closed=[x['pnl'] for x in ledger if x['action']=='卖出']
    return dict(cash=cash,curve=curve,trades=ledger,positions=list(positions.values()),realized=sum(closed),
                win=sum(x>0 for x in closed)/len(closed) if closed else None,
                drawdown=min((x['drawdown'] for x in curve),default=0),value=curve[-1]['value'] if curve else cash)

def overlay_spot(bars,start,end):
    from .data_status import _default_connection
    codes=sorted(bars)
    count=0
    with _default_connection() as connection:
        with connection.cursor() as cursor:
            for i in range(0,len(codes),200):
                group=codes[i:i+200]
                query=("SELECT date,code,open_price,new_price,pre_close_price,volume,high_price,low_price "
                       "FROM cn_stock_spot WHERE date BETWEEN %s AND %s AND code IN ("
                       +",".join(["%s"]*len(group))+")")
                cursor.execute(query,[start,end,*group])
                for d,k,o,close,prev,v,hi,lo in cursor.fetchall():
                    o,close,prev,v,hi,lo=map(num,(o,close,prev,v,hi,lo))
                    if hi>=max(o,close) and 0<lo<=min(o,close) and v>0:
                        bars[k][str(d)[:10]]=dict(open=o,close=close,prev=prev,volume=v)
                        count+=1
                    elif v<=0:
                        bars[k].pop(str(d)[:10],None)
    return count

def build_report(root,asof,c,cache=CACHE):
    index=read_csv(cache/'indices'/'000300.csv','1900-01-01')
    days=sorted(d for d in index if d<=asof and index[d]['open']>0 and index[d]['close']>0)
    if len(days)<6:raise ValueError('沪深300交易日不足')
    data,bad=load_history(root,days)
    start=min((d for book in data.values() for d in book),default=days[-1])
    days=days[max(0,days.index(start)-1):]
    codes={r['code'] for book in data.values() for rows,_,_ in book.values() for r in rows}
    bars={k:read_csv(cache/'daily_bars'/(k+'.csv'),days[0]) for k in codes}
    db_rows=overlay_spot(bars,days[0],days[-1]) if cache==CACHE else 0
    reports={}
    for key,book in data.items():
        dates=sorted(book)
        current=book[dates[-1]][1] if dates else ''
        records={}
        for h in (3,5,10,20):
            out=[]
            for i,d in enumerate(days[:-h]):
                if d not in book:continue
                rows,ver,repaired=book[d]
                record=cohort(rows,days,i,h,bars,index,c)
                record.update(version=ver,repaired=repaired)
                out.append(record)
            records[str(h)]=out
        history=[r for r in records['5'] if r['version']==current]
        decision=gate(history)
        preview=[]
        if dates:
            rows=book[dates[-1]][0]
            base=sorted([dict(r,rank=r['original_rank']) for r in rows],key=lambda r:r['rank'])
            preview=candidate(base)
        reports[key]=dict(records=records,gate=decision,version=current,invalid=bad[key],dates=dates,
                          preview=preview,account=simulate(days[days.index(dates[0]):] if dates else [],book,bars,c))
    return dict(asof=days[-1],db_rows=db_rows,days=days[1:] if days[0]<start else days,strategies=reports,config=c,
                generated_at=datetime.now().isoformat(timespec='seconds'))

def build_and_save(root,asof,c=None):
    from workers.common import write_json_atomic
    c=c or settings(root)
    report=build_report(root,asof,c)
    write_json_atomic(root/'strategy-lab.json',report)
    return report
