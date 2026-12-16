"""Desktop strategy validation and simulated accounts."""
import json
from datetime import date
from statistics import mean
import tkinter as tk
from tkinter import ttk,messagebox
import customtkinter as ctk
from .theme import table_widths
from .theme import COLORS as C,FONTS as F,card,primary_button
from ..settings import STRATEGIES
from ..account_period import RETURN_START, account_nav, account_return_text
from ..research import LABELS,config,settings

def pct(v):
    return '—' if v is None else f'{v:+.2%}'
def cash(v):
    return '—' if v is None else f'{v:,.2f}'
def avg(records,k):
    x=[r[k] for r in records if r.get(k) is not None]
    return mean(x) if x else None

class LabPage(ctk.CTkFrame):
    modes=['长期验证','前五对照','模拟持仓','交易明细','参数设置']
    def __init__(self,parent,controller):
        super().__init__(parent,fg_color=C['content_bg'])
        self.controller=controller
        self.rootdir=controller.paths.data_dir
        self.report={}
        self.titles={s.title:k for k,s in STRATEGIES.items()}
        self.strategy=tk.StringVar(value=next(iter(self.titles)))
        self.horizon=tk.StringVar(value='5 日')
        self.window=tk.StringVar(value='60 日')
        self.mode=tk.StringVar(value=self.modes[0])
        self.start=tk.StringVar(); self.end=tk.StringVar()
        self.only=tk.BooleanVar(value=True)
        bar=ctk.CTkFrame(self,fg_color='transparent')
        bar.pack(fill='x',padx=24,pady=(12,8))
        ctk.CTkSegmentedButton(bar,values=self.modes,variable=self.mode,command=self.draw,
            selected_color=C['primary'],fg_color=C['card_hover'],unselected_color=C['card_hover'],
            font=F['body_bold'],height=36).pack(side='left')
        primary_button(bar,'重新计算',self.run,width=100,height=36).pack(side='right')
        self.menu(bar,self.strategy,list(self.titles),154,'right')
        self.body=ctk.CTkFrame(self,fg_color='transparent')
        self.body.pack(fill='both',expand=True,padx=24,pady=(0,16))
    def menu(self,parent,var,values,w=100,side='left'):
        ctk.CTkOptionMenu(parent,variable=var,values=values,width=w,command=self.draw,
            fg_color=C['card_hover'],button_color=C['nav_active'],font=F['body']).pack(side=side,padx=(0,10))
    def text(self,where,msg,color='text_muted',font='body',**opts):
        t=ctk.CTkLabel(where,text=msg,font=F[font],text_color=C[color],anchor='w',justify='left')
        t.pack(**(opts or dict(fill='x',pady=2)))
        return t
    def refresh(self):
        path=self.rootdir/'strategy-lab.json'
        self.report=json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
        self.draw()
    def run(self):
        self.controller.run_backtest()
    def draw(self,*_):
        for w in self.body.winfo_children():w.destroy()
        if self.mode.get()=='参数设置':self.options();return
        if self.report and self.report.get('config')!=settings(self.rootdir):
            self.text(self.body,'参数已修改，当前仍显示上一份报告，请等待重算完成。','warning')
        if not self.report:
            self.text(self.body,'点击「重新计算」，从本地存档生成报告。');return
        info=self.report['strategies'][self.titles[self.strategy.get()]]
        d=self.report['asof']
        if not info['dates']:
            self.text(self.body,'截至 '+d+' 暂无有效的开盘前榜单。');return
        if self.mode.get()=='长期验证':self.research(info)
        elif self.mode.get()=='前五对照':self.rank(info)
        else:self.account(info['account'])
    def stats(self,items):
        area=card(self.body);area.pack(fill='x',pady=6)
        for j,(name,value) in enumerate(items):
            area.grid_columnconfigure(j,weight=1,uniform='metrics')
            ctk.CTkLabel(area,text=name,font=F['small'],text_color=C['text_muted']).grid(row=0,column=j,sticky='w',padx=14,pady=(8,0))
            color='danger' if str(value).startswith('+') else 'success' if str(value).startswith('-') else 'text'
            ctk.CTkLabel(area,text=str(value),font=F['section_title'],text_color=C[color]).grid(row=1,column=j,sticky='w',padx=14,pady=(0,10))
    def table(self,titles,widths,rows):
        frame=card(self.body);frame.pack(fill='both',expand=True,pady=5)
        frame.columnconfigure(0,weight=1);frame.rowconfigure(0,weight=1)
        sty=ttk.Style()
        sty.configure('Lab.Treeview',background=C['card'],fieldbackground=C['card'],foreground=C['text'],
                      font=F['table'],rowheight=40,borderwidth=0)
        sty.configure('Lab.Treeview.Heading',background=C['card_alt'],foreground=C['text_muted'],font=F['table_heading'],padding=6)
        sty.map('Lab.Treeview',background=[('selected',C['nav_active'])])
        t=ttk.Treeview(frame,columns=list(range(len(titles))),show='headings',style='Lab.Treeview',height=4)
        rows=list(rows)
        widths=table_widths(t,titles,widths,rows)
        for j,(name,width) in enumerate(zip(titles,widths)):
            t.heading(j,text=name)
            t.column(j,width=width,minwidth=width,anchor='center')
        y=ttk.Scrollbar(frame,command=t.yview);x=ttk.Scrollbar(frame,orient='horizontal',command=t.xview)
        t.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        t.grid(row=0,column=0,sticky='nsew',padx=(2,0),pady=(3,0))
        y.grid(row=0,column=1,sticky='ns');x.grid(row=1,column=0,sticky='ew')
        t.tag_configure('a',background=C['row_alt'])
        for j,row in enumerate(rows):t.insert('','end',values=row,tags=('a',) if j%2 else ())
        if not t.get_children():t.insert('','end',values=('暂无记录',))
        self.tree=t
        if "代码" in titles:
            def inspect_row(event):
                item=t.identify_row(event.y)
                if item and hasattr(self,"open_stock"):
                    code=t.set(item,titles.index("代码"))
                    if code:self.open_stock(code)
            t.bind("<Double-1>",inspect_row)
    def research(self,info):
        bar=ctk.CTkFrame(self.body,fg_color='transparent');bar.pack(fill='x',pady=6)
        self.menu(bar,self.window,['20 日','60 日','120 日','250 日','全部','自定义'])
        self.menu(bar,self.horizon,['3 日','5 日','10 日','20 日'])
        ctk.CTkCheckBox(bar,text='仅最新版本',variable=self.only,command=self.draw,font=F['body'],width=112).pack(side='left')
        days=self.report['days']
        if self.window.get()=='自定义':
            for var,default in ((self.start,days[0]),(self.end,days[-1])):
                if not var.get():var.set(default)
                ctk.CTkEntry(bar,width=110,textvariable=var).pack(side='left',padx=5)
            ctk.CTkButton(bar,text='应用',width=60,command=self.draw).pack(side='left')
            try:
                a,b=[date.fromisoformat(x.get()).isoformat() for x in (self.start,self.end)]
                if a>b:raise ValueError()
            except ValueError:
                self.text(self.body,'请使用 YYYY-MM-DD，起始日期不得晚于结束日期。','warning');return
            days=[d for d in days if a<=d<=b]
        elif self.window.get()!='全部':days=days[-int(self.window.get().split()[0]):]
        if not days:
            self.text(self.body,'区间内没有可用交易日。');return
        h=self.horizon.get().split()[0]
        group=[r for r in info['records'][h] if days[0]<=r['day'] and r['end']<=days[-1] and (not self.only.get() or r['version']==info['version'])]
        valid=[r for r in group if r['top'] is not None]
        for r in valid:r['excess']=r['top']-r['benchmark']
        wins=mean(r['top']>0 for r in valid) if valid else None
        value=avg(group,'ic')
        self.stats([('有效期 / 存档期',f'{len(valid)} / {len(group)}'),('前五平均净收益',pct(avg(valid,'top'))),
                    ('前五正收益期占比',f'{wins:.1%}' if wins!=None else '—'),('相对沪深300',pct(avg(valid,'excess'))),
                    ('平均 Rank IC',f'{value:+.3f}' if value!=None else '—')])
        self.text(self.body,f"{days[0]} 至 {days[-1]}  ·  实有 {len(days)} 个交易日  ·  仅含已到期信号  ·  期间可能重叠，均值不可累加",'accent')
        self.text(self.body,'分组均值    '+'     '.join(n+'  '+pct(avg(group,k)) for k,n in (('one','首名'),('three','前三'),('top','前五'),('ten','前十'),('entire','全榜'),('tail','其余'))),'text')
        self.text(self.body,f"全榜未买 {sum(r['skipped'] for r in group)} 笔，未卖或缺价 {sum(r['pending'] for r in group)} 笔，均排除出收益均值。空白为样本不足。")
        self.table(['信号日','结算日','前五','其余','全榜','沪深300','有效只数','未买 / 未卖','Rank IC','策略版本'],
                   [112,112,90,90,90,90,80,100,85,260],
                   [(r['day'],r['end'],pct(r['top']),pct(r['tail']),pct(r['entire']),pct(r['benchmark']),r['available'],
                     f"{r['skipped']} / {r['pending']}",'—' if r['ic']==None else f"{r['ic']:+.3f}",r['version']) for r in reversed(group)])
    def rank(self,info):
        g=info['gate'];rows=info['preview'];last=info['dates'][-1]
        self.stats([('下次排序条件',g['reason']),('独立五日期数',f"{g['n']} 期"),('候选减原榜',pct(g['advantage'])),('最近信号日',last)])
        self.text(self.body,'候选排序综合原名次、上涨概率、ROE 和过热惩罚，优先分散行业。候选名单仅作比较。','text')
        self.text(self.body,'同版本至少 12 个不重叠期，平均提升超过 0.1 个百分点，前后半段均改善，过半期跑赢，个股胜率不下降。')
        repaired=sum(r['repaired'] for r in info['records']['5'])
        self.text(self.body,f"截至 {self.report['asof']}  ·  {repaired} 期原排名不完整，按已发布榜单对照  ·  跳过 {info['invalid']} 份过时或异常存档",'accent')
        self.table(['候选名次','原名次','代码','名称','行业','候选得分','排名变化','入选类型'],
                   [86,80,94,125,148,95,90,135],
                   [(i,r['rank'],r['code'],r['name'],r.get('industry','—'),f"{r['trial_score']:.2f}",f"{r['rank']-i:+d}",r.get('selection_tier') or '—') for i,r in enumerate(rows,1)])
    def account(self,a):
        cfg=self.report['config']; days=a['curve']
        series=account_nav(a)
        self.stats([('总资产 / 元',cash(a['value'])),('可用现金',cash(a['cash'])),('账户收益',account_return_text(a)),
                    ('全期最大回撤',pct(a['drawdown'])),('全期已实现盈亏',cash(a['realized']))])
        stale=days[-1]['stale'] if days else 0
        period=f"账户收益自 {RETURN_START} 收盘起算"
        if series:
            base=next(r["value"] for r in days if r["day"]==RETURN_START)
            period+=f"  ·  基准资产 {cash(base)} 元"
        else:
            period+="  ·  暂无基准净值"
        self.text(self.body,f"{period}  ·  到期 {cfg['hold']} 日  ·  缺价沿用前值 {stale} 只  ·  模拟账户",'warning' if stale else 'accent')
        if self.mode.get()=='交易明细':
            self.table(['日期','动作','代码','名称','成交价','数量','税费','已实现盈亏','剩余现金','原因'],
                [112,70,90,120,90,65,75,110,118,205],
                [(r['day'],r['action'],r['code'],r['name'],f"{r['price']:.3f}" if r['qty'] else '—',r['qty'],cash(r['fee']),cash(r['pnl']),cash(r['cash']),r['reason']) for r in reversed(a['trades'])])
            return
        canvas=tk.Canvas(self.body,bg=C['card'],height=142,highlightthickness=0)
        canvas.pack(fill='x',pady=6)
        def plot(event):
            canvas.delete('all')
            if len(series)<2:
                message="起始净值  1.000    ·    下个交易日更新后显示收益曲线" if series else "暂无起算日估值"
                canvas.create_text(event.width/2,70,text=message,fill=C['text_secondary'],font=F['body'])
                return
            lo=min(series+[1])-.01;hi=max(series+[1])+.01
            y=lambda n:12+112*(hi-n)/(hi-lo)
            x=lambda i:55+(event.width-130)*i/max(1,len(series)-1)
            for n in (lo,1,hi):
                canvas.create_line(51,y(n),event.width-65,y(n),fill=C['border'],dash=(4,4))
                canvas.create_text(26,y(n),text=f'{n:.3f}',fill=C['text_muted'])
            if len(series)>1:canvas.create_line(*[p for i,n in enumerate(series) for p in (x(i),y(n))],fill=C['accent'],width=2)
            canvas.create_text(event.width-32,y(series[-1]),text=f'{series[-1]:.3f}',fill=C['accent'])
        canvas.bind('<Configure>',plot)
        self.table(['买入日','代码','名称','股数','成交价','估值价','持仓市值','浮动盈亏','状态'],
                   [115,88,120,70,90,85,115,105,148],
                   [(r['day'],r['code'],r['name'],r['qty'],f"{r['price']:.3f}",cash(r['mark']),cash(r['qty']*r['mark']),cash(r['pnl']),r['state']) for r in a['positions']])
    def options(self):
        area=card(self.body);area.pack(fill='x',pady=10)
        values={};current=settings(self.rootdir)
        for i,(k,label) in enumerate(LABELS.items()):
            row,col=divmod(i,2)
            ctk.CTkLabel(area,text=label.replace('‱','万分之'),font=F['body'],text_color=C['text']).grid(row=row,column=col*2,padx=18,pady=8,sticky='w')
            var=values[k]=tk.StringVar(value=f'{current[k]:g}')
            ctk.CTkEntry(area,textvariable=var,width=116).grid(row=row,column=col*2+1,padx=(0,24),pady=8)
        def save():
            if not self.controller.state.actions_enabled:raise RuntimeError('请等待现有任务完成')
            try:c=config({k:v.get() for k,v in values.items()})
            except ValueError as e:
                messagebox.showerror('请检查参数',str(e));return
            path=self.rootdir/'simulation-settings.json'
            temp=path.with_suffix('.tmp');temp.write_text(json.dumps(c),encoding='utf8');temp.replace(path)
            self.run()
        primary_button(self.body,'保存并重算四个账户',save,width=190).pack(anchor='w',pady=6)
        self.text(self.body,'参数对四个独立模拟账户生效。每次按当日存档重新回放，重复刷新不会重复下单。','text')
        self.text(self.body,'每天只从前五中买入未持有股票，最多五只，按整手买入。到期收盘卖，止盈止损收盘触发后下一交易日收盘执行。')
        self.text(self.body,'止盈止损设为 0 表示关闭。停牌或疑似跌停延后卖出。税费和滑点为模拟假设，近期和长期验证共用。')
        self.text(self.body,'日线估算无法还原排队成交及全部除权分红。模拟持仓覆盖所有存档版本，长期验证可切换版本。')
