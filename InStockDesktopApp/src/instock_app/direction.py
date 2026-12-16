"""Five-session daily outlook. Live inference uses only the 21 bars ending at the cursor."""
from math import sqrt, log, isfinite
from .trend import valid_price
from .direction_weights import MODELS
from .outlook import Outlook, direction_title

MARGIN = .10

NAMES = ("当日涨跌", "前四日涨跌", "中期涨跌", "近五日波动", "20 日波动",
         "收盘位置", "20 日价格位置", "短期量能", "当日量能", "均线偏离", "量价配合")


def features(rows):
    if len(rows) < 21:
        return None
    data = rows[-21:]
    if any(not valid_price(r) or not isinstance(r.get("vol"), (int, float))
           or not isfinite(r["vol"]) or r["vol"] <= 0 for r in data):
        return None
    prices = [r["c"] for r in data]
    volumes = [r["vol"] for r in data]
    ret = [b/a-1 for a,b in zip(prices,prices[1:])]
    rms = sqrt(sum(r*r for r in ret)/20)
    short = sqrt(sum(r*r for r in ret[-5:])/5)
    if rms < 1e-8:
        return None
    scale = max(rms, .005)
    last = prices[-1]
    def loc(high, low):
        return 2*(last-low)/(high-low)-1 if high>low else 0.
    recent = sum(volumes[-5:])/5
    vol = log(recent/(sum(volumes[1:])/20))
    dayvol = log(volumes[-1]/recent)
    return (ret[-1]/scale, (prices[-2]/prices[-6]-1)/scale,
            (prices[-6]/prices[0]-1)/scale, short/scale, log(scale),
            loc(data[-1]["h"],data[-1]["l"]), loc(max(prices[1:]),min(prices[1:])),
            vol, dayvol, (last/(sum(prices[1:])/20)-1)/scale,
            dayvol*ret[-1]/scale)


def contributions(values, year):
    """Select only coefficients trained on outcomes known before the signal year."""
    eligible = [y for y in MODELS if y <= year]
    if not eligible or values is None:
        return None
    cutoff, means, scales, weights = MODELS[max(eligible)]
    if int(cutoff[:4]) >= year:
        return None
    parts = [w * max(-4., min(4., (x-m)/s))
             for x, m, s, w in zip(values, means, scales, weights)]
    return sum(parts) + weights[-1], parts


def classify(score):
    """Strong signals only, also used by the original backtest."""
    return 1 if score >= MARGIN else -1 if score <= -MARGIN else 0


def daily_outlook(rows):
    """A five-session signal, independent of chart layer visibility."""
    values = features(rows)
    if values is None:
        return Outlook("数据不足", "需要至少 21 根有效日 K，并有可用的成交量和价格波动。")
    year = int(rows[-1]["day"][:4])
    result = contributions(values, year)
    if result is None:
        return Outlook("缺少模型", "该日期没有可用于回看的历史模型。")
    score, parts = result
    direction = 1 if score > 0 else -1 if score < 0 else 0
    strong = bool(classify(score))
    if not direction:
        return Outlook("信号持平", "模型得分为零，多空信号完全相抵。")
    detail = "，".join(NAMES[i] + ("偏多" if parts[i] > 0 else "偏空")
                      for i in sorted(range(len(parts)), key=lambda j: -abs(parts[j]))[:2]
                      if abs(parts[i]) > .001)
    if detail:
        detail += "。"
    if not strong:
        detail += "方向信号较弱。"
    return Outlook(direction_title(direction, strong), detail, direction)
