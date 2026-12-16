"""Price formations on a selected OHLC prefix. All indices refer to visible bars."""
from dataclasses import dataclass
from statistics import fmean

from .trend import valid_price


@dataclass(frozen=True)
class Boundary:
    index: int
    price: float
    slope: float = 0.0

    def at(self, i):
        return self.price + self.slope * (i - self.index)


@dataclass(frozen=True)
class Formation:
    name: str
    points: tuple[tuple[int, float], ...]
    upper: Boundary
    lower: Boundary
    side: int  # 1 for a top, -1 for a bottom, 0 for converging lines
    status: str
    event: int | None
    direction: int
    candidate: bool = False

    @property
    def neckline(self):
        return self.lower if self.side == 1 else self.upper

    def evidence(self):
        if not self.side:
            return {"上升三角形": "高点大致持平，低点抬升。",
                    "下降三角形": "低点大致持平，高点降低。",
                    "对称三角形": "高点降低，低点抬升。",
                    "上升楔形": "高低点抬升，下沿上升更快。",
                    "下降楔形": "高低点下移，上沿下降更快。"}[self.name]
        prices = " / ".join(f"{p:.2f}" for i, p in self.points[1::2])
        label = "肩、头、肩" if self.name.startswith("头肩") else ("峰值" if self.side == 1 else "谷值")
        return f"{label}   {prices}"

    def description(self, rows):
        i = len(rows) - 1
        if self.side:
            action = "跌破" if self.side == 1 else "突破"
            invalid = "高于" if self.side == 1 else "低于"
            limit = self.upper if self.side == 1 else self.lower
            note = f"颈线 {self.neckline.at(i):.2f}"
            if self.status in ("形成中", "已失效"):
                note += f"  ·  失效线 {limit.at(i):.2f}"
            if self.status == "形成中":
                return note, f"等待收盘{action}颈线。收盘{invalid}失效线则形态失效。"
        else:
            note = f"上沿 {self.upper.at(i):.2f}  ·  下沿 {self.lower.at(i):.2f}"
            if self.status == "形成中":
                return note, "波动范围收窄，等待收盘突破上沿或跌破下沿。"
        day = rows[self.event]["day"]
        if self.status == "已失效":
            return note, f"{day} 收盘越过失效线，原形态不再适用。"
        if self.status == "突破失效":
            return note, f"{day} 收盘回到突破线另一侧，突破未能维持。"
        action = "突破" if self.direction > 0 else "跌破"
        edge = self.upper if self.direction > 0 else self.lower
        target = "颈线" if self.side else ("上沿" if self.direction > 0 else "下沿")
        opposite = "下方" if self.direction > 0 else "上方"
        bias = "偏强" if self.direction > 0 else "偏弱"
        return note, (f"{day} 收盘{action}{target} {edge.at(self.event):.2f}。"
                      f"结构{bias}，若收盘回到{target}{opposite}，突破失效。")


def _pivots(rows, radius):
    """Reject outside bars with ambiguous high/low order and coalesce adjacent turns."""
    turns = []
    for i in range(radius, len(rows)-radius):
        window = rows[i-radius:i+radius+1]
        high, low = rows[i]["h"], rows[i]["l"]
        peak = high == max(r["h"] for r in window) and high > max(r["h"] for r in window[radius+1:])
        trough = low == min(r["l"] for r in window) and low < min(r["l"] for r in window[radius+1:])
        if peak == trough:
            continue
        side, price = (1, high) if peak else (-1, low)
        if turns and turns[-1][2] == side:
            if side * (price - turns[-1][1]) < 0:
                continue
            turns.pop()
        turns.append((i, price, side))
    return turns


def _evaluate(rows, name, points, upper, lower, side, loose=False):
    last = points[-1][0]
    n = len(rows)-1
    if upper.at(n) <= lower.at(n) or lower.at(n) <= 0:
        return None
    event, direction, status = None, 0, "形成中"
    for i in range(last+1, n+1):
        price = rows[i]["c"]
        if direction:
            line = upper if direction > 0 else lower
            if direction * (price - line.at(i)) < 0:
                status, event = "突破失效", i
                break
        elif price > upper.at(i) or price < lower.at(i):
            direction = 1 if price > upper.at(i) else -1
            # Record the crossing, even when the pivot is only identifiable later.
            event = i
            if side == direction:
                status = "已失效"
                break
            status = "已确认"
    if event is not None and n - event > ((10 if loose else 6) if status == "已确认" else 3):
        return None
    if event is None and n - last > (12 if loose else 8):
        return None
    if loose and status in ("已失效", "突破失效"):
        return None
    return Formation(name, tuple(points), upper, lower, side, status, event, direction, loose)


def _reversal(rows, group, atr, loose=False):
    side = group[0][2]
    start, end = group[0][0], group[-1][0]
    tops = [s * price for _, price, s in group[::2]]
    dips = [side * price for _, price, _ in group[1::2]]
    depth = min(tops) - max(dips)
    min_depth = 1.12 if loose else 1.65
    tolerance = min(1.3 * atr, .49 * depth) if loose else min(atr, .36 * depth)
    if depth < min_depth * atr or end - start < (2 if loose else 3) * (len(group)-1):
        return None
    if abs(tops[0] - tops[-1]) > tolerance:
        return None
    # Require an approach towards the first peak/trough, not an isolated range.
    lookback = max(0, start - min(15, end - start))
    key = "l" if side == 1 else "h"
    if start - lookback < (2 if loose else 3):
        return None
    base = min(range(lookback, start-1), key=lambda i: side * rows[i][key])
    approach = max(depth * .60, 1.15 * atr) if loose else max(depth * .85, 1.8 * atr)
    if tops[0] - side * rows[base][key] < approach:
        return None
    if side * (rows[start]["c"] - rows[base]["c"]) < (.25 if loose else .45) * atr:
        return None
    neck = Boundary(*group[1][:2])
    if len(tops) == 2:
        name = "M 型双顶" if side == 1 else "W 型双底"
    else:
        if abs(dips[0] - dips[1]) > .45 * depth:
            return None
        left, right = group[2][0] - start, end - group[2][0]
        if max(left, right) > 3 * min(left, right):
            return None
        if tops[1] - max(tops[0], tops[2]) >= max(.65 * atr, .24 * depth):
            name = "头肩顶" if side == 1 else "头肩底"
            neck = Boundary(group[1][0], group[1][1],
                            (group[3][1] - group[1][1]) / (group[3][0] - group[1][0]))
        elif max(tops) - min(tops) <= tolerance:
            name = "三重顶" if side == 1 else "三重底"
            neck = Boundary(group[1][0], side * min(dips))
        else:
            return None
    limit = Boundary(start, side * max(tops))
    if side * (group[-1][1] - neck.at(end)) < atr:
        return None
    points = [(base, rows[base][key])] + [(i, p) for i, p, _ in group]
    upper, lower = (limit, neck) if side == 1 else (neck, limit)
    return _evaluate(rows, name, points, upper, lower, side, loose)


def _convergence(rows, group, atr, loose=False):
    points = [(i, p) for i, p, _ in group]
    a, b = points[0][0], points[-1][0]
    if b - a < (8 if loose else 12):
        return None
    def fit(side):
        vs = [(i, p) for i, p, s in group if s == side]
        (x, y), (u, v) = vs[0], vs[-1]
        return Boundary(x, y, (v-y)/(u-x))
    upper, lower = fit(1), fit(-1)
    width = upper.at(a) - lower.at(a)
    end_width = upper.at(b) - lower.at(b)
    if width < (2.2 if loose else 3) * atr or not .2 * width < end_width < (.80 if loose else .74) * width:
        return None
    for i, price, side in group:
        if abs((upper if side == 1 else lower).at(i) - price) > (.78 if loose else .55) * atr:
            return None
    for i in range(a, b+1):
        if not lower.at(i) - .35 * atr <= rows[i]["c"] <= upper.at(i) + .35 * atr:
            return None
    h, l = upper.slope * (b-a), lower.slope * (b-a)
    if loose and max(abs(h),abs(l)) <= .55 * atr:
        return None
    if abs(h) <= .55 * atr:
        name = "上升三角形"
    elif abs(l) <= .55 * atr:
        name = "下降三角形"
    elif h < 0 < l:
        name = "对称三角形"
    else:
        name = "上升楔形" if h > 0 else "下降楔形"
    return _evaluate(rows, name, points, upper, lower, 0, loose)


def _candidates(rows, radius, loose=False):
    turns = _pivots(rows, radius)
    for end in range(len(turns), 2, -1):
        i = turns[end-1][0]
        if i > len(rows)-3:
            continue
        if len(rows) - 1 - i > (20 if loose else 14):
            break
        # Freeze thresholds at the final pivot, before testing a later breakout.
        atr = fmean(max(rows[j]["h"], rows[j-1]["c"]) - min(rows[j]["l"], rows[j-1]["c"])
                    for j in range(max(1, i-13), i+1))
        if atr <= 0:
            continue
        for size, fn in [(5, _reversal), (5, _convergence), (3, _reversal)]:
            if end < size:
                continue
            group = turns[end-size:end]
            if any(y[0] - x[0] < 2 for x, y in zip(group, group[1:])):
                continue
            pattern = fn(rows, group, atr, loose)
            if pattern:
                yield pattern
                break


def detect(rows, sensitive=True):
    rows = rows[-86:]
    if len(rows) < 12 or not all(map(valid_price, rows)):
        return []
    found = {}
    for radius in (2, 4, 6):
        for pattern in _candidates(rows, radius):
            found[pattern.name, pattern.points[-1][0]] = pattern
    if sensitive:
        # Preserve existing matches; extra scales and relaxed geometry are watch-only.
        occupied = {p.points[-1][0] for p in found.values()}
        for radius in (2, 3, 4, 5, 6, 1):
            for pattern in _candidates(rows, radius, True):
                last = pattern.points[-1][0]
                if last in occupied:
                    continue
                found[pattern.name, last] = pattern
                occupied.add(last)
    return sorted(found.values(), key=lambda p: (p.status in ("已确认", "形成中"),
                  not p.candidate,
                  p.event if p.event is not None else p.points[-1][0], len(p.points),
                  -p.points[0][0]), reverse=True)
