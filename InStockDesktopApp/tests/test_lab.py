import unittest
from instock_app.research import *
from workers.recent_backtest_worker import evaluate_snapshot
import pandas as pd

def history(prices):
    return {str(i):dict(open=p,close=p,volume=1) for i,p in enumerate(prices) if p}

class LabTests(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(code=f'{n:06}',rank=n,name='测试',industry=str(n%3),original_rank=n) for n in range(1,11)]
        self.days=list('012345678')
        self.cfg=config(DEFAULTS)
        self.book={d:(self.rows,'v',False) for d in self.days}
    def run_account(self,prices):
        return simulate(self.days[:len(prices)],self.book,{r['code']:history(prices) for r in self.rows},self.cfg)
    def test_no_next_day(self):
        a=self.run_account([10,None,10])
        self.assertEqual(len(a['positions']),0)
        self.assertEqual(a['value'],100000)
    def test_no_limit_up(self):
        self.assertFalse(self.run_account([10,11])['positions'])
        self.assertEqual(check('300001',dict(open=11),10),'')
        self.assertTrue(check('300001',dict(open=12),10))
    def test_deferred_exit(self):
        a=self.run_account([10,10,10,10,10,9,9.2])
        self.assertEqual({r['day'] for r in a['trades'] if r['action']=='卖出'},{'6'})
        self.assertTrue(any(r['action']=='待卖' for r in a['trades']))
        self.assertAlmostEqual(a['value'],a['realized']+100000)
    def test_replay(self):
        a=self.run_account([10]*9)
        self.assertEqual(a,self.run_account([10]*9))
        self.assertLess(a['value'],100000)
        self.assertTrue(all(r['cash']>=0 for r in a['curve']))
        self.assertAlmostEqual(a['value'],100000+a['realized']+sum(p['pnl'] for p in a['positions']))
    def test_t1(self):
        a=self.run_account([10,10])
        self.assertFalse(any(t['action']=='卖出' for t in a['trades']))
        df=pd.DataFrame([dict(date='2026-09-01',open=10,close=10),dict(date='2026-09-02',open=10,close=11)])
        x=evaluate_snapshot(self.rows[:1],{'000001':df},'2026-09-01','2026-09-02',execution=('2026-09-02','2026-09-01',self.cfg))
        self.assertTrue(x['details'][0]['mark_only'])
        self.assertIsNone(x['details'][0]['exit_date'])
    def test_archive(self):
        s=dict(generated_at='2026-12-11 18:10:00',trade_date='2026-12-11')
        self.assertTrue(archive_ok(s,'2026-12-11','2026-12-14','20261211-181100-010203'))
        self.assertFalse(archive_ok(s,'2026-12-11','2026-12-14','20261214-093000-010203'))
        s['reconstructed']=True
        self.assertFalse(archive_ok(s,'2026-12-11','2026-12-14'))
    def test_duplicate(self):
        for r in self.rows[5:]:r['original_rank']-=5
        x=evaluate_snapshot(self.rows,{},'2026-09-01','2026-09-02')
        self.assertTrue(x['summary']['baseline_repaired'])
        self.assertEqual(x['summary']['buckets']['baseline_top5']['selected_count'],5)
    def test_no_leakage(self):
        key='tech_attack'
        x=dict(rows=self.rows,source_summary={},trade_date='2026-10-01')
        evidence=dict(asof='2026-10-02',strategies={key:dict(version=version(x),gate={'enabled':True})})
        apply_order(x,evidence,STRATEGIES[key])
        self.assertFalse(x['source_summary']['head_rerank_enabled'])
        evidence['asof']='2026-09-30'
        x['rows'][0]['news_hard_risk']=True
        apply_order(x,evidence,STRATEGIES[key])
        self.assertEqual(x['rows'][0]['original_rank'],2)
        self.assertEqual(len(set(r['code'] for r in x['rows'])),10)
    def test_gate(self):
        rec=[dict(day=f'{x:03}',end=f'{x+5:03}',delta=.01,win_delta=0) for x in range(60)]
        self.assertFalse(gate(rec[:55])['enabled'])
        self.assertTrue(gate(rec)['enabled'])
        for r in rec[30:]:r['delta']=-.01
        self.assertFalse(gate(rec)['enabled'])
    def test_bad_config(self):
        for k,v in [('hold',1),('capital',float('nan')),('slip',-1)]:
            with self.assertRaises(ValueError):config({k:v})
    def test_ic(self):
        self.assertAlmostEqual(ic([(1,1),(2,3),(3,4)]),1)
        self.assertIsNone(ic([(1,1),(2,1),(3,1)]))
