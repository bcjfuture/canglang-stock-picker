"""Descriptive analysis of a chronological OHLCV prefix. No future bars or forecasts."""

from dataclasses import dataclass
from math import isfinite
from statistics import fmean


@dataclass(frozen=True)
class Zone:
    low: float
    high: float
    touches: tuple[int, ...]  # Offsets from the last bar

    @property
    def label(self):
        return f"{self.low:.2f} – {self.high:.2f}"


@dataclass(frozen=True)
class Trend:
    length: int
    slope: float
    bottom: float  # Fitted channel bounds at the current bar
    top: float
    direction: str
    support: Zone
    resistance: Zone
    pattern: str
    volume_ratio: float | None
    averages: dict[int, list[float | None]]


def moving_average(rows, n):
    closes = [r["c"] for r in rows]
    return [
        fmean(closes[i - n:i]) if i >= n else None
        for i in range(1, len(rows) + 1)
    ]


def _zone(history, key, radius):
    """Cluster local extrema confirmed by two bars on either side, before the test bar."""
    sign = 1 if key == "h" else -1
    price = history[-1]["c"]
    values = [r[key] for r in history]
    candidates = []
    for i in range(2, len(values) - 2):
        v = values[i]
        if (v - price) * sign <= radius:
            continue
        if all((v - a) * sign >= 0 for a in values[i-2:i+3]):
            if not candidates or i - candidates[-1] > 2:
                candidates.append(i)
    if not candidates:
        i = max(range(len(values)), key=lambda j: sign * values[j])
        group = [i]
    else:
        # Prefer nearby levels, rewarding repeated tests and recent pivots.
        groups = [[j for j in candidates if abs(values[j] - values[i]) <= radius]
                  for i in candidates]
        def score(indices):
            distance = abs(fmean(values[j] for j in indices) - price)
            return distance / radius - 1.6 * min(3, len(indices)) - indices[-1] / 30
        group = min(groups, key=score)
    middle = fmean(values[i] for i in group)
    return Zone(max(0, middle - radius), middle + radius,
                tuple(i - len(values) for i in group))


def valid_price(r):
    return all(isinstance(r.get(k), (int, float)) and isfinite(r[k]) for k in "ohlc") and (
        0 < r["l"] <= min(r["o"], r["c"]) <= max(r["o"], r["c"]) <= r["h"]
    )


def recent_pattern(rows):
    """Describe the last candles without implying a future reversal."""
    a, b, c = rows[-3:]
    if b["c"] < b["o"] and c["o"] <= b["c"] and c["c"] > b["o"]:
        return "阳线实体覆盖前一根阴线。"
    if b["c"] > b["o"] and c["o"] >= b["c"] and c["c"] < b["o"]:
        return "阴线实体覆盖前一根阳线。"
    if all(a[k] < b[k] < c[k] for k in ("h", "l")):
        return "近 3 根高点和低点逐步抬升。"
    if all(a[k] > b[k] > c[k] for k in ("h", "l")):
        return "近 3 根高点和低点逐步下移。"
    if c["h"] < b["h"] and c["l"] > b["l"]:
        return "本期高低点都在前一根范围内。"
    if c["h"] > b["h"] and c["l"] < b["l"]:
        return "本期波动覆盖前一根的高低点。"
    return ""


def analyze(rows):
    """Use only prior bars for key zones, channel and volume baseline."""
    rows = rows[-105:]  # 86 visible bars plus MA20 warm-up
    if len(rows) < 12 or not all(map(valid_price, rows)):
        return None
    history, current = rows[-51:-1], rows[-1]
    sample = history[-30:]
    n = len(sample)
    ranges = [max(b["h"], a["c"]) - min(b["l"], a["c"])
              for a, b in zip(sample, sample[1:])]
    atr = fmean(ranges[-14:])
    if atr <= 0 or max(r["h"] for r in sample) == min(r["l"] for r in sample):
        return None
    center = (n - 1) / 2
    mean = fmean(r["c"] for r in sample)
    xx = sum((i - center)**2 for i in range(n))
    slope = sum((i - center) * (r["c"] - mean) for i, r in enumerate(sample)) / xx
    variance = sum((r["c"] - mean)**2 for r in sample)
    fit = slope**2 * xx / variance if variance else 0
    bottom = min(r["l"] + slope * (n - i) for i, r in enumerate(sample))
    top = max(r["h"] + slope * (n - i) for i, r in enumerate(sample))
    if top - bottom < 1e-8:
        return None
    direction = "区间震荡"
    if fit >= 0.20 and abs(slope) * (n - 1) >= 1.5 * atr:
        direction = "上升通道" if slope > 0 else "下降通道"

    radius = max(0.005, 0.22 * atr)
    support = _zone(history, "l", radius)
    resistance = _zone(history, "h", radius)
    if support.high >= resistance.low:
        return None

    c = current["c"]
    if c > resistance.high:
        pattern = "上破压力区"
    elif c < support.low:
        pattern = "跌破支撑区"
    elif c >= resistance.low:
        pattern = "进入压力区"
    elif c <= support.high:
        pattern = "进入支撑区"
    elif current["h"] >= resistance.low and current["l"] <= support.high:
        pattern = "触及两区"
    elif current["h"] >= resistance.low:
        pattern = "触及压力后回落"
    elif current["l"] <= support.high:
        pattern = "触及支撑后回升"
    else:
        pattern = "两区之间运行"

    volumes = [r.get("vol") for r in history[-5:]]
    ratio = None
    if all(v and isfinite(v) and v > 0 for v in volumes + [current.get("vol")]):
        ratio = current["vol"] / fmean(volumes)
    return Trend(n, slope, bottom, top, direction, support, resistance, pattern,
                 ratio, {k: moving_average(rows, k) for k in (5, 20)})
