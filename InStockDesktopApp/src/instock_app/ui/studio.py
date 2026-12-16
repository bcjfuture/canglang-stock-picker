"""Desktop 3.2 market research views, reading immutable local reports."""

import json, math, sqlite3, statistics as st, threading, queue, datetime as dt, os
from urllib.request import urlopen
from tkinter import ttk, messagebox
import customtkinter as ctk
from .theme import table_widths
from .theme import COLORS as C, FONTS as F, card
from .atlas_charts import lines, candles, columns, blocks, ink
from .trend_view import TrendView
from .strategy_guide import guide_row
from ..account_period import RETURN_START, account_return_text
from ..settings import STRATEGIES

KEYS = list(STRATEGIES)
NAMES = [s.title for s in STRATEGIES.values()]
VIEWS = {
    "首页": "home",
    "市场情绪": "mood",
    "板块轮动": "sector",
    "多策略共振": "resonance",
    "AI 概率": "model",
    "个股诊断": "stock",
    "自选与历史": "watch",
    "因子研究": "factors",
    "回测中心": "review",
    "每日研报": "daily",
    "风险监测": "guard",
}
TARGETS = ["上涨3日", "上涨5日", "超额为正", "跌超5%", "预期净收益"]


def outperformance_key(item, descending=True):
    code, row = item
    probability = row.get("超额为正")
    if probability is None or not math.isfinite(probability):
        return (1, 0, code)
    return (0, -probability if descending else probability, code)


def fmt(x, n=2):
    return "—" if x is None else f"{x:,.{n}f}"


def pct(x):
    return "—" if x is None else f"{x:+.2%}"


def rate(x):
    return "—" if x is None else f"{x:.1%}"


def avg(vals):
    a = [v for v in vals if v is not None]
    return st.mean(a) if a else None


def load(path, fallback=None):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {} if fallback is None else fallback


def intraday(code):
    if not (code.isdigit() and len(code) == 6):
        raise ValueError("无效代码")
    symbol = (
        "sh"
        if code.startswith("6")
        else "bj"
        if code.startswith(("4", "8", "92"))
        else "sz"
    ) + code
    with urlopen(
        "https://ifzq.gtimg.cn/appstock/app/kline/mkline?param=" + symbol + ",m5,,240",
        timeout=7,
    ) as response:
        raw = json.load(response)["data"][symbol]["m5"]
    rows = []
    for a in raw:
        when = dt.datetime.strptime(a[0], "%Y%m%d%H%M").strftime("%Y-%m-%d %H:%M")
        o, c, h, l, v = map(float, a[1:6])
        if 0 < l <= min(o, c) <= max(o, c) <= h:
            rows.append(dict(day=when, o=o, c=c, h=h, l=l, vol=v))
    return rows


def weekly(rows):
    groups = {}
    for r in rows:
        key = dt.date.fromisoformat(r["day"]).isocalendar()[:2]
        v = groups.setdefault(key, dict(r, vol=0))
        v.update(
            day=r["day"],
            h=max(v["h"], r["h"]),
            l=min(v["l"], r["l"]),
            c=r["c"],
            vol=v["vol"] + r["vol"],
        )
    return list(groups.values())


class LocalStore:
    def __init__(self, root):
        self.root = root
        self.cache = {}
        self.code = ""
        self.sector = ""

    def get(self, name):
        path = self.root / (name + ".json")
        tag = path.stat().st_mtime_ns if path.exists() else 0
        if self.cache.get(name, (None,))[0] != tag:
            self.cache[name] = (tag, load(path))
        return self.cache[name][1]

    def pick(self, code):
        self.code = code

    def history(self, code):
        path = self.root / "quotes-v4.db"
        if not path.exists():
            return []
        con = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        try:
            con.row_factory = sqlite3.Row
            rows = [
                dict(r)
                for r in con.execute(
                    "select * from daily where code=? order by day", (code,)
                )
            ]
            for r in rows:
                if r["flow"] != None:
                    r["flow"] = round(r["flow"] / 1e4, 2)
            return rows
        finally:
            con.close()


class Studio(ctk.CTkFrame):
    def __init__(self, parent, window, store, name):
        super().__init__(parent, fg_color=C["content_bg"], corner_radius=0)
        self.window = window
        self.controller = window.controller
        self.store = store
        self.name = name
        self.mode = ""
        self.key = KEYS[0]
        self.selected = ""
        self.query = ""
        self.gen = 0
        self.chart_settings = {}
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=24, pady=(6, 14))

    def go(self, name):
        self.window.show_page(name)

    def open(self, code):
        self.store.pick(code)
        self.window.pages["个股诊断"].mode = "日 K"
        self.go("个股诊断")

    def display_result(self, result):
        if self.window.active_page == self.name:
            self.refresh()

    def refresh_status(self):
        if self.window.active_page == self.name:
            self.refresh()

    def refresh(self, *_):
        self.gen += 1
        for w in self.body.winfo_children():
            w.destroy()
        self.a = self.store.get("atlas")
        self.lab = self.store.get("strategy-lab")
        if not self.a:
            self.label("尚未生成市场分析，请刷新回测。")
            self.button(self.bar(), "生成分析", self.controller.run_backtest)
            return
        self.stocks = self.a["stocks"]
        self.date = self.a["day"]
        self.m = self.a["market"][-1]
        if self.date != self.lab.get("asof") or (
            self.window.data_date_text.get().strip().split(" ")[-1] > self.date
            and "—" not in self.window.data_date_text.get()
        ):
            self.label(
                "本页使用 " + self.date + " 的存档，请在回测更新完成后查看新结果。",
                C["warning"],
            )
        getattr(self, VIEWS[self.name])()

    def bar(self):
        bar = ctk.CTkFrame(self.body, fg_color="transparent")
        bar.pack(fill="x", pady=5)
        return bar

    def label(self, msg, color=None, parent=None, strong=False):
        w = ctk.CTkLabel(
            parent or self.body,
            text=msg,
            font=F["body_bold" if strong else "body"],
            text_color=color or C["text_muted"],
            anchor="w",
            justify="left",
            height=24,
        )
        if parent:
            w.pack(side="left", padx=(0, 14))
        else:
            w.pack(fill="x", pady=2)
        return w

    def button(self, parent, title, command, accent=False, left=False):
        b = ctk.CTkButton(
            parent,
            text=title,
            command=command,
            width=90,
            height=34,
            corner_radius=8,
            font=F["body_bold"],
            fg_color=C["primary"] if accent else C["card_hover"],
            hover_color=C["primary_hover"],
        )
        b.pack(side="left" if left else "right", padx=4)

    def tabs(self, options):
        b = self.bar()
        if self.mode not in options:
            self.mode = options[0]

        def select(x):
            self.mode = x
            self.refresh()

        self.seg = ctk.CTkSegmentedButton(
            b,
            values=options,
            command=select,
            selected_color=C["segment_active"],
            selected_hover_color=C["segment_hover"],
            unselected_color=C["card"],
            unselected_hover_color=C["card_alt"],
            fg_color=C["card"],
            font=F["body_bold"],
            height=36,
        )
        self.seg.set(self.mode)
        self.seg.pack(side="left", padx=(0, 12))
        return b

    def choose(self, parent):
        def change(v):
            self.key = KEYS[NAMES.index(v)]
            self.refresh()

        w = ctk.CTkOptionMenu(
            parent,
            values=NAMES,
            command=change,
            width=140,
            height=34,
            font=F["body"],
            fg_color=C["card_hover"],
            button_color=C["nav_active"],
        )
        w.set(STRATEGIES[self.key].title)
        w.pack(side="right", padx=4)

    def metrics(self, pairs):
        bar = self.bar()
        for j, p in enumerate(pairs):
            name, v = p[:2]
            color = p[2] if len(p) > 2 else C["text"]
            bar.grid_columnconfigure(j, weight=1, uniform="cards")
            box = card(bar, corner_radius=10)
            box.grid(
                row=0, column=j, sticky="nsew", padx=(0, 7 if j + 1 < len(pairs) else 0)
            )
            ctk.CTkLabel(
                box, text=name, font=F["small"], text_color=C["text_muted"], height=20
            ).pack(anchor="w", padx=13, pady=(9, 0))
            ctk.CTkLabel(
                box, text=v, font=F["section_title"], text_color=color, height=30
            ).pack(anchor="w", padx=13, pady=(0, 9))

    def table(self, heads, rows, callback=None, *, single=False, widths=None):
        if isinstance(heads, str):
            heads = heads.split()
        f = card(self.body, corner_radius=8)
        f.pack(fill="both", expand=True, pady=(7, 1))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        sty = ttk.Style()
        sty.configure(
            "Desk.Treeview",
            background=C["card"],
            fieldbackground=C["card"],
            foreground=C["text"],
            font=F["table"],
            rowheight=40,
            borderwidth=0,
        )
        sty.configure(
            "Desk.Treeview.Heading",
            background=C["card_alt"],
            foreground=C["text_muted"],
            font=F["table_heading"],
            padding=(4, 7),
            borderwidth=0,
        )
        sty.map("Desk.Treeview", background=[("selected", C["nav_active"])])
        t = ttk.Treeview(
            f,
            columns=list(range(len(heads))),
            show="headings",
            height=3,
            style="Desk.Treeview",
        )
        t.grid(row=0, column=0, sticky="nsew", padx=1, pady=2)
        v = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        h = ttk.Scrollbar(f, orient="horizontal", command=t.xview)
        v.grid(row=0, column=1, sticky="ns")
        h.grid(row=1, column=0, sticky="ew")
        t.configure(yscrollcommand=v.set, xscrollcommand=h.set)
        t.tag_configure("alt", background=C["row_alt"])
        t.tag_configure("hot", foreground=C["accent"])
        rows = list(rows)

        def sort(j, desc):
            def value(i):
                s = str(t.set(i, j)).strip().rstrip("%亿万日只天")
                try:
                    return (1, float(s.replace(",", "")))
                except ValueError:
                    return (0, "" if s == "—" else s)

            for k, i in enumerate(sorted(t.get_children(), key=value, reverse=desc)):
                t.move(i, "", k)
            t.heading(j, command=lambda: sort(j, not desc))

        widths = table_widths(t, heads, widths or [82] * len(heads), rows)
        for i, k in enumerate(heads):
            width = widths[i]
            t.column(i, anchor="center", width=width, minwidth=width)
            t.heading(i, text=k, command=lambda j=i: sort(j, True))
        for i, r in enumerate(rows):
            t.insert(
                "",
                "end",
                iid=str(i),
                values=tuple("—" if x == None else x for x in r),
                tags=("alt",) if i % 2 else (),
            )
        if not rows:
            t.insert("", "end", iid="empty", values=["暂无记录"])
        if callback:

            def click(e):
                item = t.identify_row(e.y)
                col = t.identify_column(e.x)
                if item.isdigit() and col and t.identify_region(e.x, e.y) == "cell":
                    j = int(col[1:]) - 1
                    old = rows[int(item)]
                    self.after_idle(lambda: callback(old, j))

            t.bind("<ButtonRelease-1>" if single else "<Double-1>", click)
        self.tree = t
        return t

    def home(self):
        m = self.m
        today = self.date
        b = self.bar()
        self.label(today + "   /   收盘概览", C["text"], b, True)
        self.button(b, "更新数据", lambda: self.go("数据中心"), True)
        self.button(b, "每日研报", lambda: self.go("每日研报"))
        self.button(b, "我的自选", lambda: self.go("自选与历史"))
        self.metrics(
            [
                ("市场状态", m["state"], C["accent"]),
                ("温度 / 100", fmt(m["temperature"], 1)),
                ("上涨占比", rate(m["breadth"]), ink(m["breadth"] - 0.5)),
                ("涨停 / 跌停估算", f"{m['upcount']} / {m['downcount']}"),
                ("成交额 · 亿元", fmt(m["amount"], 0)),
            ]
        )
        self.label(
            "市场温度与上涨广度    /    近 40 期，单位为分或百分点",
            C["text"],
            strong=True,
        )
        hist = self.a["market"][-40:]
        lines(
            self.body,
            [r["day"] for r in hist],
            {
                "温度": [r["temperature"] for r in hist],
                "上涨占比": [r["breadth"] * 100 for r in hist],
                "站上 20 日线占比": [
                    100 * r["above"] if r["above"] != None else None for r in hist
                ],
            },
            height=160,
        )
        self.guides = guide_row(self.body, self.lab_open)
        self.label(
            "环境观察组    "
            + self.a["focus"]
            + "    ·    "
            + self.risk()
            + f"    ·    账户收益自 {RETURN_START} 收盘起算",
            C["accent"],
        )
        self.table(
            "策略 最近存档 入选只数 账户收益 全期最大回撤 全期平仓胜率 排序状态",
            [
                (
                    s.title,
                    v["dates"][-1] if v["dates"] else "—",
                    len(v["preview"]),
                    account_return_text(v["account"]),
                    pct(a["drawdown"]),
                    rate(a["win"]),
                    v["gate"]["reason"],
                )
                for k, s in STRATEGIES.items()
                for v in [self.lab["strategies"][k]]
                for a in [
                    self.a["metrics"].get(k, dict.fromkeys(["ret", "drawdown", "win"]))
                ]
            ],
            lambda r, j: self.lab_open(r[0]),
            single=True,
            widths=[155, 120, 105, 110, 110, 115, 130],
        )

    def lab_open(self, title):
        lab = self.window.pages["验证与持仓"]
        lab.strategy.set(title)
        lab.mode.set("模拟持仓")
        self.go("验证与持仓")

    def risk(self):
        return (
            "风险高，观察空仓情景"
            if self.m["state"] == "极端下跌"
            else "风险偏高，关注回撤"
            if self.m["temperature"] < 36 or (self.m["sigma"] or 0) > 0.02
            else "常规风险，关注集中度"
        )

    def mood(self):
        m = self.m
        self.metrics(
            [
                ("估计炸板率", rate(m["broken"])),
                ("最高连板", str(m["height"]) + " 日"),
                ("行业前十更替率", rate(m["rotation"])),
                ("20 日日波动率", rate(m["sigma"])),
                ("涨幅中位数", fmt(m["median"]) + "%"),
            ]
        )
        self.label(
            f"{self.date}   {m['adv']} / {m['count']} 只上涨  ·  站上 20 日线 {rate(m['above'])}（覆盖 {m['cover']} 只）  ·  成交额变化 {pct(m['ratio'] - 1 if m['ratio'] else None)}",
            C["text"],
        )
        self.label(
            "环境适配检验    ·    前五等权五日净收益，比较四策略齐备的榜单，期间可能重叠",
            C["accent"],
        )
        states = {
            "单边上涨": "科技进攻、郑希景气",
            "震荡上涨": "郑希景气、反弹趋势",
            "横盘震荡": "全市场、反弹趋势",
            "单边下跌": "全市场精选",
            "放量反转": "反弹趋势、科技进攻",
            "极端下跌": "空仓观察",
        }
        self.label(
            "当期为 "
            + m["state"]
            + "    ·    "
            + self.risk()
            + "。分组检验只调整观察顺序，不改模拟仓位。"
        )
        self.table(
            "市场状态 观察策略 样本期数 观察组 四策略均值 差值",
            [
                (
                    state,
                    title,
                    v.get("n", 0),
                    pct(v.get("model")),
                    pct(v.get("base")),
                    pct(v["model"] - v["base"]) if v else "—",
                )
                for state, title in states.items()
                for v in [self.a["adaptive"].get(state, {})]
            ],
            widths=[112, 212, 110, 105, 114, 106],
        )

    def sector(self):
        b = self.tabs(["行业强度", "阶段检验", "成分联动"])
        self.button(b, "板块预测", lambda: self.go("板块预测"))
        if self.mode == "阶段检验":
            s = self.a["sectors"]
            self.metrics(
                [
                    ("已评估信号日", str(s.get("days", 0))),
                    ("前十累计样本", str(s.get("n", 0))),
                    ("跑赢基准", rate(s.get("hit"))),
                    ("实际进入前十", rate(s.get("precision"))),
                ]
            )
            self.label(
                "上方为历史预测存档。下表按行业阶段检验未来 5 日涨幅之和相对行业均值的表现，样本存在重叠。"
            )
            self.table(
                "阶段 行业日数 跑赢同业占比 平均差值",
                [
                    (k, n, rate(w), fmt(l) + " 个百分点")
                    for k, (n, w, l) in self.a["phases"].items()
                ],
            )
        elif self.mode == "成分联动":
            names = [x["sector"] for x in self.a["boards"]]
            if not names:
                return
            name = self.store.sector if self.store.sector in names else names[0]
            menu = ctk.CTkOptionMenu(b, values=names, command=self.board)
            menu.set(name)
            menu.pack(side="right", padx=8)
            self.pool([r for r in self.stocks.values() if r.get("sector") == name])
        else:
            boards = self.a["boards"]
            self.label(
                "主力净流入绝对值前 15 行业   /   亿元    ·    点击热力图或双击表格查看成分股。领涨股按涨幅排序。"
            )
            blocks(
                self.body,
                [
                    (r["sector"], r["cash"], fmt(r["cash"], 1))
                    for r in sorted(boards, key=lambda u: -abs(u["cash"] or 0))[:15]
                ],
                height=147,
                selected=self.board,
            )
            self.table(
                "行业 强度 日变化 阶段 涨幅 上涨占比 样本 净流入亿 领涨股",
                [
                    (
                        r["sector"],
                        fmt(r["strength"], 1),
                        fmt(r["delta"], 1),
                        r["phase"],
                        fmt(r["ch"]) + "%",
                        rate(r["breadth"]),
                        r["n"],
                        fmt(r["cash"]),
                        r["leader"],
                    )
                    for r in boards
                ],
                lambda r, j: (
                    self.open(next(x["code"] for x in boards if x["sector"] == r[0]))
                    if j == 8
                    else self.board(r[0])
                ),
                widths=[160, 85, 86, 85, 90, 92, 75, 100, 132],
            )

    def board(self, s):
        self.store.sector = s
        self.mode = "成分联动"
        self.refresh()

    def resonance(self):
        self.tabs(["两策略以上", "全部入选", "重合检验"])
        if self.mode == "重合检验":
            self.label(
                "按同一天、同一股票的交集除以并集计算历史重合率。重合度越高，共振得分折扣越大。"
            )
            self.table(
                ["策略"] + NAMES,
                [
                    [n] + [rate(v) for v in row]
                    for n, row in zip(NAMES, self.a["matrix"])
                ],
            )
            return
        hits = [
            r for r in self.a["resonance"] if self.mode == "全部入选" or r["count"] >= 2
        ]
        self.label(
            f"{self.date}    ·    {len(hits)} 只    ·    策略列为排名。综合分考虑历史超额、策略重合、资金持续性和板块变化。双击诊断。",
            C["accent"],
        )
        self.table(
            "代码 名称 共振数 全市场 科技 反弹 景气 连续日 名次提升 综合分",
            [
                [r["code"], self.stocks.get(r["code"], {}).get("name"), r["count"]]
                + [r["keys"].get(k) for k in KEYS]
                + [r["streak"], r["move"], r["points"]]
                for r in hits
            ],
            lambda r, j: self.open(r[0]),
        )

    def model(self):
        b = self.tabs(["概率观察", "滚动检验"])
        self.label("LightGBM    /    " + self.date, C["accent"], b)
        if self.mode == "概率观察":
            self.label(
                "仅研究展示，未接管选股。按次日开盘至目标日收盘计算。风险列为第 5 日末净收益低于 −5% 的概率。"
            )
            self.label(
                "部分模型未胜过历史均值。默认按 5 日跑赢沪深 300 概率降序，点击列名排序，双击进入诊断。",
                C["warning"],
            )
            ranked = sorted(self.a["forecast"].items(), key=outperformance_key)
            tree = self.table(
                "代码 名称 3日上涨 5日上涨 5日跑赢沪深300 5日亏逾5% 5日预期净收益",
                [
                    [k, self.stocks[k]["name"]]
                    + [rate(row.get(n)) for n in TARGETS[:-1]]
                    + [pct(row.get(TARGETS[-1]))]
                    for k, row in ranked
                ],
                lambda r, j: self.open(r[0]),
            )

            def sort_outperformance(descending=False):
                # Keep the original item IDs so double-click opens the correct stock.
                order = sorted(
                    range(len(ranked)),
                    key=lambda i: outperformance_key(ranked[i], descending),
                )
                for position, i in enumerate(order):
                    tree.move(str(i), "", position)
                tree.heading(4, command=lambda: sort_outperformance(not descending))

            tree.heading(4, command=sort_outperformance)
        else:
            self.label(
                "每 15 个交易日重新训练，训练标签在验证期前结束。验证每隔 5 个交易日取样，同日不同股票仍可能相关。"
            )
            self.label(
                "概率用 Brier 分数，收益用平均绝对误差，均越低越好。基线为同期训练集均值，校准误差按十分组加权。"
            )
            self.table(
                "目标 训练样本 验证样本 折数 模型误差 基线误差 校准误差 结果",
                [
                    (
                        r["target"],
                        r["train"],
                        r["count"],
                        r["folds"],
                        fmt(r["loss"], 5),
                        fmt(r["base"], 5),
                        rate(r["cal"]),
                        "误差较低" if r["loss"] < r["base"] else "未改善",
                    )
                    for r in self.a["valid"]
                ],
            )

    def pool(self, pool):
        self.label(
            "双击查看诊断和加入自选    ·    资金为主力净流入，单位为万元。评分缺失分项按中性 50 分计算。"
        )
        self.table(
            "代码 名称 行业 收盘 涨幅 资金 行业强度 覆盖因子 综合分",
            [
                (
                    r["code"],
                    r["name"],
                    r["sector"],
                    fmt(r["c"]),
                    fmt(r["ch"]) + "%",
                    fmt(r["flow"] / 10000, 0) if r.get("flow") != None else "—",
                    fmt(r.get("strength"), 1),
                    str(r["complete"]) + "/8",
                    fmt(r["score"]),
                )
                for r in sorted(pool, key=lambda a: -a["score"])
            ],
            lambda r, j: self.open(r[0]),
            widths=[96, 120, 150, 82, 86, 120, 95, 92, 82],
        )

    def search(self, b):
        q = ctk.CTkEntry(b, width=175, height=34, placeholder_text="股票代码或名称")
        q.pack(side="left", padx=(0, 4))
        q.insert(0, self.query)

        def execute(*_):
            txt = q.get().strip()
            if not txt:
                return
            found = [k for k, v in self.stocks.items() if k == txt or v["name"] == txt]
            if not found:
                found = [
                    k for k, v in self.stocks.items() if txt in k or txt in v["name"]
                ]
            if len(found) == 1:
                self.open(found[0])
            elif found:
                watch = self.window.pages["自选与历史"]
                watch.mode = "股票搜索"
                watch.query = txt
                self.go("自选与历史")
            else:
                messagebox.showinfo("暂无数据", "当前行情快照没有匹配的股票。")

        q.bind("<Return>", execute)
        self.button(b, "查询", execute, True, True)

    def watch(self):
        self.tabs(["我的自选", "股票搜索", "历史入选"])
        b = self.bar()
        self.search(b)
        if self.mode == "我的自选":
            saved = load(self.store.root / "watch-v4.json", [])
            self.label(
                f"已保存 {len(saved)} 只    ·    在个股诊断中添加或移除，自选名单仅存于本机。",
                C["accent"],
            )
            self.pool([self.stocks[k] for k in saved if k in self.stocks])
        elif self.mode == "历史入选":
            self.signals(self.a["signals"])
        else:
            self.pool(
                [
                    r
                    for k, r in self.stocks.items()
                    if self.query in k or self.query in r["name"]
                ]
            )

    def signals(self, rows):
        self.table(
            "信号日 策略 排名 代码 名称 因子分 3日净收益 5日净收益",
            [
                (
                    r["day"],
                    STRATEGIES[r["key"]].title,
                    r["rank"],
                    r["code"],
                    r["name"] or self.stocks.get(r["code"], {}).get("name"),
                    fmt(r["score"]),
                    pct(r["y3"]),
                    pct(r["y5"]),
                )
                for r in rows
            ],
            lambda r, j: self.open(r[3]),
            widths=[122, 150, 75, 98, 145, 90, 110, 110],
        )

    def stock(self):
        code = self.store.code or (
            self.a["resonance"][0]["code"]
            if self.a["resonance"]
            else next(iter(self.stocks))
        )
        b = self.bar()
        self.search(b)
        if code not in self.stocks:
            self.label("当前快照缺少 " + code + " 的行情，以下仅列存档。")
            self.signals([r for r in self.a["signals"] if r["code"] == code])
            return
        r = self.stocks[code]
        self.store.code = code
        self.label(r["name"] + "  " + code + "   " + r["sector"], C["text"], b, True)
        path = self.store.root / "watch-v4.json"
        saved = load(path, [])

        def toggle():
            if code in saved:
                saved.remove(code)
            else:
                saved.append(code)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(saved), encoding="utf8")
            tmp.replace(path)
            self.refresh()

        self.button(b, "移除自选" if code in saved else "加入自选", toggle)
        self.metrics(
            [
                ("收盘 / " + self.date[5:], fmt(r["c"])),
                ("日涨幅", fmt(r["ch"]) + "%", ink(r["ch"])),
                ("行业强度", fmt(r["strength"], 1)),
                (
                    "主力净额 · 万元",
                    fmt(r["flow"] / 10000, 0) if r["flow"] != None else "—",
                ),
                ("综合因子分", fmt(r["score"], 1), C["accent"]),
            ]
        )
        self.tabs(
            [
                "日 K",
                "周 K",
                "5 分钟",
                "资金流",
                "财务估值",
                "入选与收益",
                "评分趋势",
                "原因与风险",
            ]
        )
        rows = self.store.history(code)
        history = [x for x in self.a["signals"] if x["code"] == code]
        if self.mode == "入选与收益":
            valid = {x["day"]: x["y5"] for x in history if x["y5"] != None}
            vals = list(valid.values())
            self.label(
                f"去重后已评估 {len(vals)} 期，五日均值 {pct(avg(vals))}，正收益比例 {rate(avg([x > 0 for x in vals]))}。未到期或缺价留空。"
            )
            cuts = [-math.inf, -0.05, 0, 0.05, math.inf]
            self.label(
                "五日分布    "
                + "     ".join(
                    f"{n}  {sum(a <= x < b for x in vals)} 期"
                    for n, a, b in zip(
                        ["低于 −5%", "−5% 至 0", "0 至 5%", "5% 以上"], cuts, cuts[1:]
                    )
                ),
                C["accent"],
            )
            self.signals(history)
        elif self.mode == "原因与风险":
            risks = []
            if r["volatility"] and r["volatility"] >= 3:
                risks.append("近 20 日日涨跌幅波动较高")
            if r["draw"] and r["draw"] < -0.12:
                risks.append("较近 20 日高点回撤超过 12%")
            if (r["flow"] or 0) < 0:
                risks.append("当日主力净流出")
            if r["complete"] < 8:
                risks.append("因子数据不完整")
            if "ST" in r["name"].upper():
                risks.append("名称含风险警示标识")
            if r["pe"] and r["pe"] < 0:
                risks.append("市盈率为负")
            txt = [
                "风险观察    "
                + ("  /  ".join(risks) or "未触发本页基础阈值，仍需观察其他风险"),
                "",
            ]
            txt += ["   ".join(f"{k} {fmt(r[k], 1)}" for k in self.a["factors"]), ""]
            for x in history[:10]:
                txt += [
                    x["day"]
                    + "   "
                    + STRATEGIES[x["key"]].title
                    + "   第 "
                    + str(x["rank"])
                    + " 名",
                    x["reason"] or "无入选理由记录",
                    x["risk"],
                    "",
                ]
            if not history:
                txt += ["历史榜单中未发现该股票。"]
            self.textbox("\n".join(txt))
        elif self.mode == "财务估值":
            self.label(
                f"PE  {fmt(r['pe'])}    PB  {fmt(r['pb'])}    ROE  {fmt(r['roe'])}%    利润同比  {fmt(r['growth'])}%    每股经营现金流  {fmt(r['cf'])}",
                C["text"],
            )
            self.label("按历史可用行情日展示快照，空值不补零。")
            self.table(
                "日期 收盘 PE PB 八因子评分",
                [
                    (v["day"], fmt(v["c"]), fmt(v["pe"]), fmt(v["pb"]), fmt(v["score"]))
                    for v in reversed(rows)
                ],
            )
        elif self.mode == "评分趋势":
            self.label("八因子综合评分    /    全部可用日线，缺失因子按 50 分处理。")
            lines(
                self.body,
                [x["day"] for x in rows],
                {"综合评分": [x["score"] for x in rows]},
                expand=True,
            )
        elif self.mode == "5 分钟":
            label = self.label(
                "正在请求腾讯公开行情，仅发送证券代码。分时数据按来源时间展示。"
            )
            gen = self.gen
            q = queue.Queue()

            def run():
                try:
                    q.put(intraday(code))
                except Exception:
                    q.put([])

            def poll():
                if gen != self.gen or not self.winfo_exists():
                    return
                if q.empty():
                    self.after(160, poll)
                    return
                data = q.get()
                if not data:
                    label.configure(text="暂无可用五分钟行情，可切换日 K 或稍后重试。")
                    return
                label.configure(
                    text="腾讯五分钟行情   ·   最新 "
                    + data[-1]["day"]
                    + "   ·   与收盘快照的日期可能不同"
                )
                self.trend_view = TrendView(self.body, data, self.mode, self.chart_settings)

            threading.Thread(target=run, daemon=True).start()
            self.after(160, poll)
        elif self.mode == "资金流":
            self.label("主力净流入（万元）与成交量")
            candles(self.body, rows, "flow")
        else:
            self.trend_view = TrendView(
                self.body,
                weekly(rows) if self.mode == "周 K" else rows,
                self.mode,
                self.chart_settings,
            )

    def factors(self):
        b = self.tabs(["因子分析", "权重检验", "全市场评分"])
        if self.mode == "全市场评分":
            self.pool(self.stocks.values())
            return
        self.choose(b)
        r = self.a["strategies"].get(self.key)
        if not r:
            self.label("可用样本不足。")
            return
        if self.mode == "因子分析":
            self.label(
                f"同日横截面相关性    ·    {r['n']} 期榜单中各分项与未来 5 日净收益的平均 Rank IC    ·    含历史版本"
            )
            desc = [
                "五日动量、价格相对二十日均线",
                "主力净流入占成交额及其五日均值",
                "ROE、利润同比、每股经营现金流",
                "行业强度与上涨广度",
                "量比乘涨幅、成交额",
                "正 PE、正 PB 的倒序分位",
                "市场温度与当日相对涨幅",
                "波动、近期回撤和流动性",
            ]
            self.table(
                "因子 基准权重 平均RankIC 评分依据",
                [
                    (n, str(w) + "%", fmt(v, 3), desc[i])
                    for i, (n, w, v) in enumerate(
                        zip(self.a["factors"], self.a["weights"], r["factors"])
                    )
                ],
                widths=[120, 115, 136, 475],
            )
        else:
            self.metrics(
                [
                    ("滚动验证期数", str(r["trials"])),
                    ("前五平均提升", pct(r["gain"])),
                    ("跑赢原榜比例", rate(r["wins"])),
                ]
            )
            self.label(
                "四组候选权重按已结束的历史样本选择，至少 20 期训练，每隔 5 个交易日验证。最新候选只供研究。"
            )
            self.table(
                "因子 基准权重 最新候选",
                [
                    (n, str(w) + "%", str(v) + "%")
                    for n, w, v in zip(
                        self.a["factors"], self.a["weights"], r["weights"]
                    )
                ],
            )

    def guard(self):
        bar = self.bar()
        self.choose(bar)
        self.button(bar, "模拟持仓", lambda: self.lab_open(STRATEGIES[self.key].title))
        self.label(self.date + "   收盘风险监测", C["accent"], bar, True)
        g = self.a.get("guard", {}).get(self.key)
        if not g:
            self.label("请刷新回测，生成风险监测结果。")
            return
        a = self.lab["strategies"][self.key]["account"]
        c = self.lab["config"]
        self.metrics(
            [
                ("当前仓位", rate(g["exposure"])),
                ("今日盈亏 / 元", fmt(g["today"]), ink(g["today"])),
                ("当前回撤", pct(g["draw"])),
                ("持仓同步跌 5% / 元", fmt(-0.05 * g["exposure"] * a["value"])),
            ]
        )
        self.label(
            "当前提醒    " + ("  /  ".join(g["warnings"]) or "未触发阈值"),
            C["warning"] if g["warnings"] else C["accent"],
        )
        self.label(
            f"开仓上限为单股 {c['weight']:g}%、行业 {c['industry']:g}%。收盘超限只提示，不强制卖出。情景损失不含额外滑点和费用。"
        )
        rows = []
        for p in a["positions"]:
            val = p["mark"] * p["qty"]
            w = val / a["value"]
            sector = g["weights"][p["industry"]]
            alert = (
                "超限"
                if w > c["weight"] / 100 or sector > c["industry"] / 100
                else "正常"
            )
            rows.append(
                (
                    p["code"],
                    p["name"],
                    p["industry"],
                    rate(w),
                    rate(sector),
                    fmt(p["pnl"]),
                    p["state"],
                    alert,
                )
            )
        self.table(
            "代码 名称 行业 个股权重 行业权重 浮动盈亏 退出状态 集中度",
            rows,
            lambda r, j: self.open(r[0]),
            widths=[96, 115, 135, 95, 95, 118, 145, 78],
        )

    def review(self):
        bar = self.tabs(["净值", "回撤", "月度收益", "排名分组", "近期对比"])
        self.button(bar, "刷新回测", self.controller.run_backtest, True)
        self.choose(bar)
        summary = self.a["metrics"].get(self.key)
        if not summary:
            self.label("当前策略暂无完整模拟净值。")
            return
        a = summary
        self.metrics(
            [
                ("全期回测收益", pct(a["ret"]), ink(a["ret"])),
                ("最大回撤", pct(a["drawdown"])),
                ("平仓胜率", rate(a["win"])),
                ("盈亏比", fmt(a["ratio"])),
                ("夏普比率", fmt(a["sharpe"])),
                ("相对沪深300", pct(a["excess"])),
            ]
        )
        groups = self.lab["strategies"]
        value = account_return_text(groups[self.key]["account"])
        self.label(f"账户收益  {value}    ·    自 {RETURN_START} 收盘起算    ·    上方指标为全期回测", C["accent"])
        marks = self.a["indices"]
        if self.mode in ("净值", "回撤"):
            days = self.lab["days"]
            series = {}
            for k, v in groups.items():
                curve = {r["day"]: r for r in v["account"]["curve"]}
                series[STRATEGIES[k].title] = [
                    (
                        curve[d]["value"] / self.lab["config"]["capital"]
                        if self.mode == "净值"
                        else curve[d]["drawdown"]
                    )
                    if d in curve
                    else None
                    for d in days
                ]
            if self.mode == "净值":
                for label, values in marks.items():
                    if values:
                        first = values[min(values)]
                        series[label] = [
                            values[d] / first if d in values else None for d in days
                        ]
            lines(self.body, days, series, self.mode == "回撤", height=191)
            self.label(
                "全期曲线从各自首个可用日开始。夏普使用日收益年化及零无风险利率。"
            )
        elif self.mode == "月度收益":
            months = sorted(
                {m for v in self.a["metrics"].values() for m in v["months"]}
            )
            self.label("所选策略各月净值变化    ·    首尾月份可能不完整")
            blocks(
                self.body,
                [(m, a["months"].get(m), pct(a["months"].get(m))) for m in months],
                cols=3,
                height=150,
            )
        elif self.mode == "排名分组":
            rec = groups[self.key]["records"]["5"]
            self.label(
                "所选策略历次榜单，前 N 名等权五日净收益均值，含不同历史版本及重叠信号。"
            )
            columns(
                self.body,
                [
                    (n, avg([r.get(k) for r in rec]))
                    for n, k in zip(
                        ["第一名", "前三", "前五", "前十", "全部", "第五名后"],
                        ["one", "three", "top", "ten", "entire", "tail"],
                    )
                ],
                170,
            )
        self.label(
            "近期榜单    ·    1 日为浮盈亏，点击任一收益格展开个股明细。", C["accent"]
        )
        recent = self.store.get("recent-backtest-latest")

        def data(k, i):
            return (
                recent.get("offsets", {})
                .get(str(i), {})
                .get("profiles", {})
                .get(k, {})
                .get("summary", {})
            )

        def detail(row, j):
            p = self.window.pages["近期明细"]
            self.go("近期明细")
            p._select_profile(
                1 if j == 1 else 3 if j == 2 else 5, KEYS[NAMES.index(row[0])]
            )

        self.table(
            "策略 1日浮盈 3日净收益 5日净收益 5日胜率 5日超额 5日前五",
            [
                [s.title]
                + [pct(data(k, i).get("mean_net_return")) for i in (1, 3, 5)]
                + [
                    rate(data(k, 5).get("win_rate")),
                    pct(data(k, 5).get("excess_return")),
                    pct(
                        data(k, 5)
                        .get("buckets", {})
                        .get("top5", {})
                        .get("mean_net_return")
                    ),
                ]
                for k, s in STRATEGIES.items()
            ],
            detail,
            single=True,
            widths=[150, 110, 110, 110, 104, 104, 104],
        )

    def textbox(self, text):
        w = ctk.CTkTextbox(
            self.body,
            fg_color=C["card"],
            text_color=C["text"],
            font=("Microsoft YaHei UI", 14),
            wrap="word",
            border_spacing=18,
        )
        w.pack(fill="both", expand=True, pady=8)
        w.insert("1.0", text)
        w.configure(state="disabled")

    def daily(self):
        path = self.store.root / "reports"
        dates = sorted((p.stem for p in path.glob("????-??-??.txt")), reverse=True)
        if not dates:
            self.label("首次完整回测后自动生成。")
            return
        b = self.bar()

        def change(x):
            self.selected = x
            self.refresh()

        menu = ctk.CTkOptionMenu(b, values=dates, command=change)
        if self.selected not in dates:
            self.selected = dates[0]
        menu.set(self.selected)
        menu.pack(side="left", padx=(0, 12))
        self.label("本地生成    ·    每次回测后写入当日文件", C["accent"], b)
        self.button(b, "打开报告目录", lambda: os.startfile(path))
        self.textbox((path / (self.selected + ".txt")).read_text(encoding="utf-8-sig"))
