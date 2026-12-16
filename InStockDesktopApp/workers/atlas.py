"""Local daily feature store. No trading or order interfaces."""

import json, math, statistics as st, sys, sqlite3, datetime as dt
from collections import defaultdict
import pandas as pd
import numpy as np
from instock_app.settings import STRATEGIES, AppPaths
from instock_app.research import CACHE, num, load_history, read_csv, ic
from instock_app.data_status import _default_connection
from workers.backtest_worker import fetch_index_bars

ROOT = AppPaths.default().data_dir
KEYS = list(STRATEGIES)
FACTORS = ["趋势", "资金", "基本面", "板块", "量价", "估值", "情绪", "风控"]
WEIGHTS = [20, 15, 15, 15, 10, 10, 5, 10]
COLS = (
    "day code name o h l c prev vol amount ch sector pe pb roe growth cf flow".split()
)
SQL = """SELECT s.date,s.code,s.name,s.open_price,s.high_price,s.low_price,s.new_price,s.pre_close_price,
s.volume,s.deal_amount,s.change_rate,COALESCE(q.industry,s.industry),COALESCE(q.pe9,s.pe),
COALESCE(q.pbnewmrq,s.pbnewmrq),COALESCE(q.roe_weight,s.roe_weight),
COALESCE(q.netprofit_yoy_ratio,s.netprofit_yoy_ratio),q.per_netcash_operate,f.fund_amount
FROM cn_stock_spot s LEFT JOIN cn_stock_selection q ON s.code=q.code AND s.date=q.date
LEFT JOIN cn_stock_fund_flow f ON s.code=f.code AND s.date=f.date
WHERE s.date=%s AND s.volume>0 AND s.open_price>0 AND s.new_price>0
AND s.high_price>=GREATEST(s.new_price,s.open_price) AND s.low_price<=LEAST(s.open_price,s.new_price)
AND s.low_price>0 ORDER BY s.code"""


def quotes(days, root=ROOT):
    cache = root / "atlas-cache"
    cache.mkdir(exist_ok=True)
    with _default_connection() as con, con.cursor() as cur:
        cur.execute(
            "select date,count(*) from cn_stock_spot where date between %s and %s group by date",
            (days[0], days[-1]),
        )
        counts = {str(d): n for d, n in cur.fetchall()}
        for d in days:
            if d not in counts:
                continue
            p = cache / f"{d}-{counts[d]}.csv.gz"
            if p.exists() and d != days[-1]:
                continue
            cur.execute(SQL, (d,))
            z = pd.DataFrame(cur.fetchall(), columns=COLS)
            tmp = p.with_suffix(".tmp")
            z.to_csv(
                tmp, index=False, compression={"method": "gzip", "compresslevel": 1}
            )
            tmp.replace(p)
    return pd.concat(
        [
            pd.read_csv(
                cache / f"{d}-{counts[d]}.csv.gz", dtype={"day": str, "code": str}
            )
            for d in days
            if d in counts
        ],
        ignore_index=True,
    )


def calendar(asof):
    idx = read_csv(CACHE / "indices/000300.csv", "2000-01-01")
    return sorted(d for d in idx if d <= asof)[-285:], idx


def mean(x):
    a = [float(v) for v in x if v is not None and math.isfinite(v)]
    return sum(a) / len(a) if a else None


def regime(temp, ret, trend, ratio):
    if ret <= -0.03 or temp < 19:
        return "极端下跌"
    if ret > 0.012 and trend < 0 and ratio >= 1.15:
        return "放量反转"
    if trend < -0.025 or temp < 36:
        return "单边下跌"
    if trend > 0.035 and temp > 65:
        return "单边上涨"
    if temp > 55:
        return "震荡上涨"
    return "横盘震荡"


ADAPT = {
    "极端下跌": [],
    "单边下跌": [0],
    "放量反转": [2, 1],
    "单边上涨": [1, 3],
    "震荡上涨": [3, 2],
    "横盘震荡": [0, 2],
}


def features(z, days, idx):
    z = z.copy().sort_values(["code", "day"])
    z["sector"] = z.sector.fillna("未分类")
    z["seq"] = z.day.map({d: i for i, d in enumerate(days)})
    g = z.groupby("code", sort=False)

    def roll(k, n, mode="mean", minimum=None):
        return getattr(g[k].rolling(n, min_periods=minimum or n), mode)().reset_index(
            level=0, drop=True
        )

    z["ma20"] = roll("c", 20).where(z.seq - g.seq.shift(19) == 19)
    z["above"] = (z.c > z.ma20).where(z.ma20.notna()).astype(float)
    z["mom"] = z.c / g.c.shift(5) - 1
    z["volatility"] = roll("ch", 20, "std", 5)
    z["draw"] = z.c / roll("c", 20, "max", 5) - 1
    z["volumeRatio"] = z.vol / roll("vol", 10, "mean", 3)
    z["money"] = z.flow / z.amount.where(z.amount > 0)
    z["persist"] = roll("money", 5, "mean", 3)
    z["up"] = z.ch > 0
    lim = np.select(
        [z.code.str.startswith(("30", "68")), z.code.str.startswith(("4", "8", "92"))],
        [0.20, 0.30],
        0.10,
    )
    z["ceiling"] = (z.prev > 0) & (
        z.c >= np.floor(z.prev * (1 + lim) * 100 + 0.500001) / 100
    )
    z["floor"] = (z.prev > 0) & (
        z.c <= np.floor(z.prev * (1 - lim) * 100 + 0.500001) / 100
    )
    z["touch"] = (z.prev > 0) & (
        z.h >= np.floor(z.prev * (1 + lim) * 100 + 0.500001) / 100
    )
    z["streak"] = z.ceiling.groupby(
        [z.code, (~z.ceiling | (g.seq.diff() != 1)).cumsum()]
    ).cumsum()
    z["posflow"] = z.flow.gt(0)
    z["inflow_days"] = roll("posflow", 5, "sum", 5).where(
        roll("flow", 5, "count", 1) == 5
    )
    sector = (
        z[z.sector != "未分类"]
        .groupby(["day", "sector"])
        .agg(
            ch=("ch", "mean"),
            breadth=("up", "mean"),
            n=("code", "size"),
            flow=("flow", "sum"),
            amount=("amount", "sum"),
            coverage=("flow", "count"),
        )
        .reset_index()
    )
    sector = sector[sector.n >= 3].copy()
    sector["cash"] = sector.flow.where(sector.coverage > 0) / 1e8
    sector["flowrate"] = sector.flow.where(sector.coverage > 0) / sector.amount
    sg = sector.groupby("sector")
    sector["m3"] = (
        sg.ch.rolling(3, min_periods=2).mean().reset_index(level=0, drop=True)
    )

    def sp(k):
        return sector.groupby("day")[k].rank(pct=True).fillna(0.5) * 100

    sector["strength"] = (
        0.30 * sp("ch") + 0.30 * sp("m3") + 0.20 * sp("flowrate") + 0.20 * sp("breadth")
    )
    sector["delta"] = sector.strength - sg.strength.shift(1)
    sector["phase"] = np.select(
        [
            sector.strength.lt(35),
            sector.delta.gt(20) & sector.strength.ge(55),
            sector.strength.gt(68) & sector.breadth.gt(0.55) & sector.delta.ge(0),
        ],
        ["退潮", "启动", "加速"],
        "分歧",
    )
    sector["future"] = (
        sg.ch.shift(-1)
        .groupby(sector.sector)
        .transform(lambda x: x.iloc[::-1].rolling(5).sum().iloc[::-1])
    )
    sector.loc[
        sg.day.shift(-5).map({d: i for i, d in enumerate(days)})
        - sector.day.map({d: i for i, d in enumerate(days)})
        != 5,
        "future",
    ] = np.nan
    sector["relative"] = sector.future - sector.groupby("day").future.transform("mean")
    phases = {
        k: [len(v), float((v.relative > 0).mean()), float(v.relative.mean())]
        for k, v in sector.dropna(subset=["relative"]).groupby("phase")
    }
    sector = sector.sort_values(["day", "strength"], ascending=[True, False])
    top = sector.groupby("day").head(10).groupby("day").sector.apply(set).to_dict()
    market = (
        z.groupby("day")
        .agg(
            count=("code", "size"),
            adv=("up", "sum"),
            breadth=("up", "mean"),
            above=("above", "mean"),
            cover=("above", "count"),
            amount=("amount", "sum"),
            upcount=("ceiling", "sum"),
            downcount=("floor", "sum"),
            touch=("touch", "sum"),
            height=("streak", "max"),
            median=("ch", "median"),
        )
        .sort_index()
    )
    market["ratio"] = market.amount / market.amount.shift(1)
    market["amount"] /= 1e8
    market["broken"] = 1 - market.upcount / market.touch.replace(0, np.nan)
    market["temperature"] = (
        100
        * (
            0.4 * market.breadth
            + 0.25 * market.above.fillna(0.5)
            + 0.20 * (0.5 + market["median"] / 6).clip(0, 1)
            + 0.15
            * (0.5 + (market.upcount - market.downcount) / market["count"] * 10).clip(
                0, 1
            )
        )
    ).round(1)
    for d, row in market.iterrows():
        j = days.index(d)
        if j < 1:
            continue
        ret = idx[d]["close"] / idx[days[j - 1]]["close"] - 1
        trend = idx[days[j - 1]]["close"] / idx[days[max(0, j - 21)]]["close"] - 1
        market.loc[d, "index_change"] = ret
        market.loc[d, "sigma"] = st.pstdev(
            [
                idx[days[i]]["close"] / idx[days[i - 1]]["close"] - 1
                for i in range(max(1, j - 19), j + 1)
            ]
        )
        market.loc[d, "state"] = regime(row.temperature, ret, trend, row.ratio)
        if days[j - 1] in top and d in top:
            market.loc[d, "rotation"] = 1 - len(top[d] & top[days[j - 1]]) / max(
                1, len(top[days[j - 1]])
            )
    z = z.merge(
        sector[["day", "sector", "strength", "delta"]], on=["day", "sector"], how="left"
    )
    z["temperature"] = z.day.map(market.temperature)

    def rank(v):
        return (
            v.replace([np.inf, -np.inf], np.nan).groupby(z.day).rank(pct=True).mul(100)
        )

    def mix(*args):
        return pd.concat(args, axis=1).mean(axis=1)

    z["趋势"] = mix(rank(z.mom), rank(z.c / z.ma20))
    z["资金"] = mix(rank(z.money), rank(z.persist))
    z["基本面"] = mix(rank(z.roe), rank(z.growth), rank(z.cf))
    z["板块"] = z.strength
    z["量价"] = mix(rank(z.volumeRatio * z.ch.clip(-5, 5)), rank(z.amount))
    z["估值"] = mix(rank(-z.pe.where(z.pe > 0)), rank(-z.pb.where(z.pb > 0)))
    z["情绪"] = 0.55 * z.temperature + 0.45 * rank(z.ch)
    z["风控"] = mix(rank(-z.volatility), rank(z.draw), rank(z.amount))
    z["complete"] = z[FACTORS].notna().sum(axis=1)
    z["score"] = z[FACTORS].fillna(50).dot(np.array(WEIGHTS) / 100)
    recent = z[z.day == days[-1]].copy()
    leader = (
        recent.sort_values(["ch", "amount"], ascending=False)
        .drop_duplicates("sector")
        .set_index("sector")
    )
    boards = sector[sector.day == days[-1]].copy()
    boards["leader"] = boards.sector.map(leader.name)
    boards["code"] = boards.sector.map(leader.code)
    return z, market.reset_index(), boards.drop(columns=["future", "relative"]), phases


def records(x):
    return json.loads(
        x.replace([np.inf, -np.inf], np.nan).to_json(
            orient="records", force_ascii=False, double_precision=6
        )
    )


def persist(z, root):
    path = root / "quotes-v4.tmp"
    fields = "day code o h l c vol amount flow pe pb score prev ch".split()
    with sqlite3.connect(path) as db:
        z[fields].to_sql("daily", db, if_exists="replace", index=False, chunksize=3000)
        db.execute("create index by_stock on daily(code,day)")
    db.close()
    path.replace(root / "quotes-v4.db")


def outcomes(z, days, idx, c):
    z = z.sort_values(["code", "day"]).copy()
    g = z.groupby("code")
    up = np.select(
        [z.code.str.startswith(("30", "68")), z.code.str.startswith(("4", "8", "92"))],
        [0.20, 0.30],
        0.10,
    )
    z["canbuy"] = (z.o < np.floor(z.prev * (1 + up) * 100 + 0.500001) / 100) & (
        z.prev > 0
    )
    cost = c["capital"] * c["weight"] / 100
    slip = c["slip"] / 1e4
    buy = cost + max(c["minimum"], cost * c["commission"] / 1e4)
    for h in (3, 5):
        exact = (g.seq.shift(-1) - z.seq == 1) & (g.seq.shift(-h) - z.seq == h)
        gross = g.c.shift(-h) / g.o.shift(-1)
        sell = cost * gross * (1 - slip) / (1 + slip)
        valid = exact & g.canbuy.shift(-1).eq(True) & g.floor.shift(-h).eq(False)
        z["y" + str(h)] = (
            (
                sell
                - np.maximum(c["minimum"], sell * c["commission"] / 1e4)
                - sell * c["tax"] / 1e4
            )
            / buy
            - 1
        ).where(valid)
    z["bench"] = z.day.map(
        {
            d: idx[days[i + 5]]["close"] / idx[days[i + 1]]["open"] - 1
            for i, d in enumerate(days[:-5])
        }
    )
    return z


def predict(train, current):
    """Five independent targets. Purge open label windows before each walk-forward fold."""
    path = str(ROOT.parent / "ml_runtime")
    if path not in sys.path:
        sys.path.insert(0, path)
    import lightgbm as lgb

    cols = FACTORS + [
        "mom",
        "volatility",
        "draw",
        "ch",
        "money",
        "inflow_days",
        "volumeRatio",
        "temperature",
        "score",
    ]
    targets = ["上涨3日", "上涨5日", "超额为正", "跌超5%", "预期净收益"]
    train = train.drop_duplicates(["day", "code"]).sort_values("seq").copy()
    train["上涨3日"] = (train.y3 > 0).where(train.y3.notna()).astype(float)
    train["上涨5日"] = (train.y5 > 0).where(train.y5.notna()).astype(float)
    train["超额为正"] = (train.y5 > train.bench).where(train.y5.notna()).astype(float)
    train["跌超5%"] = (train.y5 < -0.05).where(train.y5.notna()).astype(float)
    train["预期净收益"] = train.y5
    dates = sorted(train.seq.unique())
    if len(dates) < 36 or current.empty:
        return {}, []

    def fit(a, b, t):
        cls = t != "预期净收益"
        model = lgb.train(
            dict(
                objective="binary" if cls else "regression",
                seed=41,
                num_threads=2,
                verbosity=-1,
                learning_rate=0.045,
                num_leaves=6,
                max_depth=3,
                min_data_in_leaf=65,
                lambda_l2=6,
                deterministic=True,
                force_col_wise=True,
            ),
            lgb.Dataset(a[cols].to_numpy(float), label=a[t].to_numpy(float)),
            num_boost_round=38,
        )
        return model.predict(b[cols].to_numpy(float), num_threads=2)

    predictions = {k: {} for k in current.code}
    stats = []
    for t in targets:
        sample = train.dropna(subset=[t])
        truth = []
        forecast = []
        naive = []
        folds = 0
        horizon = 3 if t == "上涨3日" else 5
        for j in range(35, len(dates), 15):
            cutoff = dates[j]
            a = sample[sample.seq + horizon < cutoff]
            b = sample[
                (sample.seq >= cutoff)
                & (sample.seq < cutoff + 15)
                & ((sample.seq - dates[35]) % 5 == 0)
            ]
            if len(a) < 180 or b.empty or a[t].nunique() < 2:
                continue
            forecast.extend(fit(a, b, t))
            truth.extend(b[t])
            naive.extend([a[t].mean()] * len(b))
            folds += 1
        if not truth or len(sample) < 180 or sample[t].nunique() < 2:
            continue
        pred = np.array(forecast)
        actual = np.array(truth)
        error = lambda v: (
            np.mean(abs(v - actual))
            if t == "预期净收益"
            else np.mean((v - actual) ** 2)
        )
        cal = 0
        for lo in np.arange(0, 1, 0.1):
            group = (pred >= lo) & (pred < lo + 0.1)
            if group.any():
                cal += group.mean() * abs(pred[group].mean() - actual[group].mean())
        stats.append(
            dict(
                target=t,
                count=len(truth),
                train=len(sample),
                folds=folds,
                loss=float(error(pred)),
                base=float(error(np.array(naive))),
                avg=float(pred.mean()),
                actual=float(actual.mean()),
                cal=float(cal) if t != "预期净收益" else None,
            )
        )
        for code, v in zip(current.code, fit(sample, current, t)):
            predictions[code][t] = float(v)
    return predictions, stats


def archive_frame(book):
    rows = []
    for k, h in book.items():
        for d, (group, ver, _) in h.items():
            for r in group:
                rows.append(
                    dict(
                        day=d,
                        code=r["code"],
                        key=k,
                        rank=r["rank"],
                        orig=r["original_rank"],
                        version=ver,
                        reason=str(r.get("reason") or "")[:340],
                        risk=str(r.get("risk") or "")[:160],
                    )
                )
    return pd.DataFrame(
        rows, columns="day code key rank orig version reason risk".split()
    )


def adaptive(records, market):
    states = dict(zip(market.day, market.state))
    bydate = defaultdict(dict)
    for k, v in records.items():
        for r in v["records"]["5"]:
            if r["top"] is not None:
                bydate[r["day"]][k] = r["top"]
    stats = defaultdict(list)
    for d, values in sorted(bydate.items()):
        state = states.get(d)
        if state not in ADAPT or len(values) != 4:
            continue
        choose = ADAPT[state]
        x = mean(values[KEYS[i]] for i in choose) if choose else 0
        stats[state].append((x, mean(values.values())))
    return {
        s: dict(n=len(v), model=mean(a for a, b in v), base=mean(b for a, b in v))
        for s, v in stats.items()
    }


def compare_weights(sample):
    report = {}
    for key in KEYS:
        z = sample[sample.key == key].copy()
        z = z.sort_values(["day", "orig"])
        if z.empty:
            continue
        choices = [
            WEIGHTS,
            [10, 10, 20, 10, 5, 20, 5, 20],
            [25, 20, 10, 20, 10, 5, 5, 5],
            [10, 15, 15, 10, 10, 5, 5, 30],
        ]
        matrix = z[FACTORS].fillna(50).to_numpy()
        for i, wt in enumerate(choices):
            z["s" + str(i)] = matrix @ np.array(wt) / 100
        results = []
        corr = defaultdict(list)
        for d, q in z.groupby("day"):
            if len(q) < 7 or q.seq.isna().any() or q.y5.notna().sum() < 5:
                continue
            for f in FACTORS:
                pairs = list(q[[f, "y5"]].dropna().itertuples(index=False, name=None))
                val = ic(pairs)
                if val is not None:
                    corr[f].append(val)
            a = q.y5.to_numpy()
            scores = [
                float(
                    a[np.argsort(-q["s" + str(j)].to_numpy(), kind="stable")[:5]].mean()
                )
                for j in range(4)
            ]
            # Freeze membership before looking at exit availability.
            if not np.isfinite(a[:5]).all() or not np.isfinite(scores).all():
                continue
            results.append((int(q.seq.iloc[0]), scores, float(a[:5].mean())))
        tests = []
        last = -1
        for i, (seq, score, base) in enumerate(results):
            previous = [scores for j, scores, _ in results[:i] if j + 5 < seq]
            if len(previous) < 20 or seq < last + 5:
                continue
            best = int(np.argmax(np.mean(previous, axis=0)))
            tests.append(score[best] - base)
            last = seq
        best = (
            int(np.argmax(np.mean([r[1] for r in results], axis=0))) if results else 0
        )
        report[key] = dict(
            weights=choices[best],
            trials=len(tests),
            gain=mean(tests),
            wins=mean(v > 0 for v in tests),
            factors=[mean(corr[k]) for k in FACTORS],
            n=len(results),
        )
    return report


def resonance(sample, asof, days, strategies):
    latest = sample[sample.day == asof]
    history = sample[sample.day < asof]
    sets = {k: set(zip(q.day, q.code)) for k, q in history.groupby("key")}

    def similarity(a, b):
        x, y = sets.get(a, set()), sets.get(b, set())
        return len(x & y) / max(1, len(x | y))

    eff = {}
    for k, v in strategies.items():
        scores = [
            r["top"] - r["benchmark"]
            for r in v["records"]["5"]
            if r["top"] is not None and r["end"] <= asof
        ]
        eff[k] = max(0.75, min(1.25, 1 + (mean(scores[-40:]) or 0) * 10))
    ans = []
    for code, g in latest.groupby("code"):
        ranks = dict(zip(g.key, g["rank"]))
        allrank = sample[sample.code == code].groupby("day")["rank"].min().to_dict()
        streak = 0
        for d in reversed(days):
            if d not in allrank:
                break
            streak += 1
        move = (
            allrank.get(days[-2], 0) - min(ranks.values())
            if days[-2] in allrank
            else None
        )
        quality = sum(
            eff[k] / (1 + sum(similarity(k, j) for j in ranks if j != k)) for k in ranks
        )
        first = g.iloc[0]
        strength = num(first.delta)
        score = (
            quality * 25
            + min(streak, 5) * 2
            + num(first.inflow_days) * 2
            + min(5, max(-5, strength / 4))
            + num(first.score, 50) * 0.25
        )
        ans.append(
            dict(
                code=code,
                keys=ranks,
                count=len(ranks),
                streak=streak,
                move=move,
                points=round(score, 2),
                unique=round(quality, 2),
            )
        )
    return sorted(ans, key=lambda a: (-a["count"], -a["points"])), [
        [similarity(a, b) for b in KEYS] for a in KEYS
    ]


def sector_stats(root, asof):
    path = root / "sector_forecast/evaluations.json"
    if not path.exists():
        return {}
    snapshots = {}
    for tag, r in sorted(
        json.loads(path.read_text(encoding="utf8")).get("runs", {}).items()
    ):
        data = r.get("universes", {}).get("industry", [])[:10]
        if data and (r.get("exit_date") or "9999") <= asof:
            snapshots[r["as_of"]] = data
    rows = [
        s
        for batch in snapshots.values()
        for s in batch
        if s.get("excess_return") is not None
    ]
    return dict(
        n=len(rows),
        days=len(snapshots),
        hit=mean(r["excess_return"] > 0 for r in rows),
        precision=mean(bool(r.get("actual_top10")) for r in rows),
    )


def performance(lab, idx, other):
    view = {}
    capital = lab["config"]["capital"]
    for key, v in lab["strategies"].items():
        a = v["account"]
        curve = a["curve"]
        if not curve:
            continue
        wealth = [r["value"] / capital for r in curve]
        changes = [b / a - 1 for a, b in zip(wealth, wealth[1:]) if a > 0]
        pnl = [r["pnl"] for r in a["trades"] if r["action"] == "卖出"]
        won = mean(x for x in pnl if x > 0)
        lost = mean(-x for x in pnl if x < 0)
        months = {}
        start = 1.0
        for row, x in zip(curve, wealth):
            month = row["day"][:7]
            if month not in months:
                months[month] = [start, x]
            months[month][1] = x
            start = x
        view[key] = dict(
            ret=wealth[-1] - 1,
            drawdown=a["drawdown"],
            win=a["win"],
            ratio=won / lost if won and lost else None,
            sharpe=mean(changes) / st.stdev(changes) * math.sqrt(252)
            if len(changes) > 1 and st.stdev(changes) > 0
            else None,
            excess=wealth[-1]
            - idx[curve[-1]["day"]]["close"] / idx[curve[0]["day"]]["close"],
            months={k: b / a - 1 for k, (a, b) in months.items() if a},
        )
    return view, {
        name: {d: src[d]["close"] for d in lab["days"] if d in src}
        for name, src in [("沪深300", idx), ("中证1000", other)]
    }


def daily_text(out, stocks):
    m = out["market"][-1]
    d = out["day"]

    def f(x, unit=""):
        return "暂无" if x is None else f"{x:.2f}" + unit

    lines = [
        f"沧浪之水  /  {d} 收盘研究",
        "",
        f"当日状态为{m['state']}，温度 {m['temperature']:.1f} 分。可用的 {m['count']} 只股票中有 {m['adv']} 只上涨，涨幅中位数 {m['median']:.2f}%。",
        f"样本成交额 {m['amount']:,.0f} 亿元，较上一期变化 {m['ratio'] - 1:+.1%}。估算涨停 {m['upcount']} 家、跌停 {m['downcount']} 家。",
        f"市场环境对应的观察组为 {out['focus']}。按历史存档分组的比较存在持有期重叠。",
        "",
        "行业动向",
    ]
    for r in out["boards"][:4]:
        lines.append(
            f"{r['sector']}   {r['phase']}   平均涨幅 {r['ch']:+.2f}%   上涨占比 {r['breadth']:.1%}   净流入 {f(r['cash'], ' 亿元')}"
        )
    lines += ["", "跨策略重合"]
    hits = [r for r in out["resonance"] if r["count"] >= 2]
    lines += (
        ["当日没有跨策略重复入选。"]
        if not hits
        else [
            f"{r['code']}  {stocks.get(r['code'], {}).get('name', '')}   {r['count']} 个策略入选   连续 {r['streak']} 个交易日"
            for r in hits[:6]
        ]
    )
    lines += ["", "模型跟踪"]
    for r in out["valid"]:
        metric = "平均绝对误差" if r["target"] == "预期净收益" else "Brier 分数"
        lines.append(
            f"{r['target']}   {metric} {r['loss']:.4f}   基线 {r['base']:.4f}   样本外 {r['count']} 条"
        )
    risks = sorted(
        [(k, v) for k, v in out["forecast"].items() if "跌超5%" in v],
        key=lambda p: -p[1]["跌超5%"],
    )
    if risks:
        k, v = risks[0]
        lines.append(
            f"观察池中，{stocks[k]['name']} 的五日末净亏损超过 5% 的模型估计为 {v['跌超5%']:.1%}，在本期估计中最高。"
        )
    lines += ["", "账户监测"]
    for key, info in out["guard"].items():
        lines.append(
            f"{STRATEGIES[key].title}    仓位 {info['exposure']:.1%}    当前回撤 {info['draw']:.1%}    "
            + ("、".join(info["warnings"]) or "未触发监测阈值")
        )
    lines += [
        "",
        "风险与数据说明",
        "本报告由本地规则及 LightGBM 结果自动汇总，仅供研究。预测基于历史入选股，未用于自动交易。",
        "数据来自本机行情及榜单，可能存在缺失、样本选择与版本变化。涨跌停按日线近似估算，非逐笔成交统计。",
    ]
    return "\n".join(lines)


def guard(lab):
    reports = {}
    for k, info in lab["strategies"].items():
        a = info["account"]
        cfg = lab["config"]
        total = a["value"]
        positions = a["positions"]
        weights = defaultdict(float)
        for p in positions:
            weights[p["industry"]] += p["qty"] * p["mark"] / total
        warnings = []
        if max(weights.values(), default=0) > cfg["industry"] / 100 + 0.00001:
            warnings.append("行业集中度超限")
        if any(
            p["qty"] * p["mark"] / total > cfg["weight"] / 100 + 0.00001
            for p in positions
        ):
            warnings.append("单股权重超限")
        if any(p["pending"] for p in positions):
            warnings.append("待退出")
        draw = a["curve"][-1]["drawdown"] if a["curve"] else 0
        if draw <= -0.1:
            warnings.append("回撤达到10%")
        if a["curve"] and a["curve"][-1]["stale"]:
            warnings.append("估值缺价")
        reports[k] = dict(
            exposure=1 - a["cash"] / total,
            draw=draw,
            warnings=warnings,
            weights=dict(weights),
            today=total
            - (a["curve"][-2]["value"] if len(a["curve"]) > 1 else cfg["capital"]),
        )
    return reports


def build(root=ROOT, progress=lambda n, msg: None):
    lab = json.loads((root / "strategy-lab.json").read_text(encoding="utf8"))
    d = lab["asof"]
    days, idx = calendar(d)
    progress(97, "更新市场宽度、板块轮动与八项因子")
    z, m, boards, phases = features(quotes(days, root), days, idx)
    if m.iloc[-1].day != d:
        raise ValueError("市场日线与回测日期不一致")
    persist(z, root)
    z = outcomes(z, days, idx, lab["config"])
    latest = z[z.day == d]
    stockcols = [
        "code",
        "name",
        "sector",
        "ch",
        "c",
        "pe",
        "pb",
        "roe",
        "growth",
        "cf",
        "flow",
        "inflow_days",
        "score",
        "complete",
        "volatility",
        "draw",
        "strength",
        "amount",
        "delta",
    ] + FACTORS
    stocks = {r["code"]: r for r in records(latest[stockcols])}
    book, _ = load_history(root, days)
    frame = archive_frame(book)
    sample = frame.merge(z, on=["day", "code"], how="left")
    current = latest[latest.code.isin(frame[frame.day == d].code)]
    progress(98, "按时间滚动检验模型、策略和因子")
    forecast, valid = predict(sample.dropna(subset=["seq"]), current)
    overlap, matrix = resonance(sample, d, days, lab["strategies"])
    strategies = compare_weights(sample)
    indexpath = root / "indices/000852.csv"
    other = read_csv(indexpath, days[0])
    if d not in other:
        try:
            fetch_index_bars("000852", days[0], d, indexpath.parent)
            other = read_csv(indexpath, days[0])
        except Exception:
            pass
    metrics, indices = performance(lab, idx, other)
    signals = records(
        sample[
            [
                "day",
                "code",
                "key",
                "rank",
                "name",
                "score",
                "reason",
                "risk",
                "y3",
                "y5",
            ]
        ].sort_values("day", ascending=False)
    )
    focus = (
        "、".join(STRATEGIES[KEYS[i]].title for i in ADAPT.get(m.iloc[-1].state, []))
        or "空仓观察"
    )
    out = dict(
        day=d,
        market=records(m),
        boards=records(boards),
        phases=phases,
        resonance=overlap,
        matrix=matrix,
        metrics=metrics,
        adaptive=adaptive(lab["strategies"], m),
        focus=focus,
        forecast=forecast,
        valid=valid,
        strategies=strategies,
        sectors=sector_stats(root, d),
        indices=indices,
        weights=WEIGHTS,
        factors=FACTORS,
        signals=signals,
        stocks=stocks,
        date_counts={k: len(book[k]) for k in KEYS},
        generated=dt.datetime.now().isoformat(timespec="seconds"),
    )
    out["guard"] = guard(lab)
    text = daily_text(out, stocks)
    progress(99, "保存分析和每日研究报告")
    location = root / "reports"
    location.mkdir(exist_ok=True)
    (location / (d + ".txt")).write_text(text, encoding="utf-8-sig")
    out["text"] = text
    dest = root / "atlas.json"
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
        encoding="utf8",
    )
    tmp.replace(dest)
    return out


if __name__ == "__main__":
    r = build(progress=lambda i, m: print(i, m, flush=True))
    print(
        len(r["stocks"]),
        len(r["signals"]),
        len(r["forecast"]),
        r["sectors"],
        r["valid"],
    )
