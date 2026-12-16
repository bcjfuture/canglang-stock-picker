"""A transparent reading of the selected chart, not a price forecast."""
from dataclasses import dataclass
from statistics import fmean

from .trend import valid_price


@dataclass(frozen=True)
class Outlook:
    title: str
    detail: str
    direction: int = 0
    mixed: bool = False


def direction_title(direction, strong):
    if not direction:
        return "信号持平"
    if direction > 0:
        return "看多" if strong else "偏多"
    return "看空" if strong else "偏空"


def _sign(delta):
    return 1 if delta > 1e-9 else -1 if delta < -1e-9 else 0


def diagnose(rows, matches=(), partial=False):
    """One vote each for price, MA alignment and momentum. One recent confirmed break gets two."""
    window = rows[-20:]
    if len(window) < 6 or not all(map(valid_price, window)):
        return Outlook("数据不足", "至少需要 6 根有效 K 线。")
    closes = [r["c"] for r in window]
    fast = fmean(closes[-5:])
    price = _sign(closes[-1] - fast)
    period = 20 if len(window) == 20 else 10 if len(window) >= 10 else 0
    trend = _sign(fast - fmean(closes[-period:])) if period else 0
    change = closes[-1] / closes[-6] - 1
    momentum = _sign(change)
    votes = [price, trend, momentum]
    reasons = ["收盘" + {1:"高于", -1:"低于", 0:"等于"}[price] + "MA5"]
    if period:
        reasons.append("MA5" + {1:"高于", -1:"低于", 0:"等于"}[trend] + f"MA{period}")
    reasons.append(f"近 5 期{change:+.2%}")
    # Never count a permissive match, unfinished candle, or multiple versions of a break.
    last = min(86, len(rows)) - 1
    signals = [p for p in matches if not p.candidate and p.status == "已确认"
               and p.event is not None and 0 <= last - p.event <= 4
               and not (partial and p.event == last)]
    conflict = False
    if signals:
        latest = max(p.event for p in signals)
        directions = {p.direction for p in signals if p.event == latest}
        if len(directions) == 1:
            direction = next(iter(directions))
            votes.append(direction * 2)
            reasons.append("形态向上突破" if direction > 0 else "形态向下跌破")
        else:
            conflict = True
            reasons.append("形态方向冲突，未计入")
    score = sum(votes)
    mixed = min(votes) < 0 < max(votes) or conflict
    strong = not mixed and abs(score) >= 2
    if not score and (momentum or price):
        score = momentum or price
        reasons.append("平票按近 5 期涨跌判断" if momentum else "平票按收盘与 MA5 判断")
    if not score:
        return Outlook("信号持平", "价格持平或多空信号完全相抵。")
    return Outlook(direction_title(score, strong), "，".join(reasons) + "。",
                   _sign(score), mixed)
