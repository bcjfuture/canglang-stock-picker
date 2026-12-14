import tkinter as tk
import math
from .theme import COLORS as C

PALETTE = ["#57B6FF", "#40D6BB", "#F7B75E", "#CE95FF", "#A3AEC5", "#F781A4"]
UP = "#FF6574"
DOWN = "#33D4A0"
FONT = ("Microsoft YaHei UI", 10)


def ink(v):
    return UP if v > 0 else DOWN if v < 0 else C["text_muted"]


def chart(parent, fn, height=214, expand=False):
    c = tk.Canvas(
        parent,
        bg=C["card"],
        highlightthickness=0,
        height=height,
        width=40,
        cursor="crosshair",
    )
    c.pack(fill="both" if expand else "x", expand=expand, pady=5)

    def paint(e):
        c.delete("all")
        if e.width > 120 and e.height > 60:
            fn(c, e.width, e.height)

    c.bind("<Configure>", paint)
    c.bind("<Leave>", lambda _: c.delete("hover"))
    return c


def lines(parent, labels, series, percent=False, height=228, expand=False):
    def draw(c, w, h):
        values = [
            v
            for col in series.values()
            for v in col
            if v is not None and math.isfinite(v)
        ]
        if not values or len(labels) < 2:
            c.create_text(
                w / 2, h / 2, text="暂无足够的历史数据", fill=C["text_muted"], font=FONT
            )
            return
        lo = min(values)
        hi = max(values)
        span = max(0.001, hi - lo)
        x = lambda i: 76 + (w - 110) * i / max(1, len(labels) - 1)
        y = lambda v: h - 36 - (h - 89) * (v - lo) / span
        fmt = lambda v: "—" if v is None else f"{v:.1%}" if percent else f"{v:.2f}"
        for j in range(4):
            value = lo + j * span / 3
            c.create_line(76, y(value), w - 28, y(value), fill="#28313E")
            c.create_text(
                65,
                y(value),
                anchor="e",
                text=fmt(value),
                fill=C["text_muted"],
                font=FONT,
            )
        for j in range(5):
            i = round((len(labels) - 1) * j / 4)
            c.create_text(
                x(i), h - 14, text=labels[i][-5:], fill=C["text_muted"], font=FONT
            )
        for j, (name, col) in enumerate(series.items()):
            color = PALETTE[j % len(PALETTE)]
            left = 22 + j * (w - 32) / len(series)
            c.create_line(left, 21, left + 16, 21, width=3, fill=color)
            c.create_text(
                left + 24, 21, text=name, fill=C["text"], font=FONT, anchor="w"
            )
            pts = []
            for i, v in enumerate(list(col) + [None]):
                if v is None:
                    if len(pts) >= 4:
                        c.create_line(*pts, fill=color, width=2)
                    pts = []
                    continue
                pts.extend([x(i), y(v)])

        def hover(e):
            c.delete("hover")
            i = min(
                len(labels) - 1,
                max(0, round((e.x - 76) / (w - 110) * (len(labels) - 1))),
            )
            c.create_line(
                x(i), 40, x(i), h - 33, fill="#627188", dash=(3, 4), tags="hover"
            )
            t = (
                labels[i]
                + "    "
                + "    ".join(n + " " + fmt(v[i]) for n, v in series.items())
            )
            c.create_rectangle(0, 0, w, 40, fill="#16293C", outline="", tags="hover")
            c.create_text(
                14, 20, text=t, font=FONT, fill=C["text"], anchor="w", tags="hover"
            )

        c.bind("<Motion>", hover)

    return chart(parent, draw, height, expand)


def blocks(parent, items, cols=5, height=202, selected=None):
    def draw(c, w, h):
        n = max(1, math.ceil(len(items) / cols))
        width = (w - 14) / cols
        step = (h - 14) / n
        cap = max([abs(v) for _, v, _ in items if v is not None] + [0.01])
        for i, (label, v, txt) in enumerate(items):
            left = 8 + i % cols * width
            top = 8 + i // cols * step
            color = "#242B36"
            if v is not None:
                val = min(1, (abs(v) / cap) ** 0.6)
                rgb = (
                    (55 + int(val * 105), 34 + int(val * 10), 50 + int(val * 20))
                    if v > 0
                    else (13, 52 + int(val * 72), 51 + int(val * 48))
                )
                color = "#%02x%02x%02x" % rgb
            tag = "b" + str(i)
            c.create_rectangle(
                left,
                top,
                left + width - 4,
                top + step - 4,
                fill=color,
                outline="",
                tags=tag,
            )
            c.create_text(
                left + width / 2,
                top + step / 2 - 2,
                text=label + "   " + txt,
                fill=C["text"],
                font=FONT,
                tags=tag,
            )
            if selected:
                c.tag_bind(tag, "<Button-1>", lambda e, k=label: selected(k))

    return chart(parent, draw, height)


def columns(parent, group, height=210):
    def draw(c, w, h):
        mx = max([abs(v) for n, v in group if v is not None] + [0.001])
        step = w / len(group)
        mid = h / 2 - 10
        c.create_line(10, mid, w - 10, mid, fill="#465266")
        for j, (name, v) in enumerate(group):
            x = (j + 0.5) * step
            if v != None:
                y = mid - (h / 2 - 44) * v / mx
                c.create_rectangle(
                    x - step * 0.19, mid, x + step * 0.19, y, fill=ink(v), outline=""
                )
                c.create_text(
                    x,
                    y - 14 if v >= 0 else y + 12,
                    text=f"{v:+.2%}",
                    fill=ink(v),
                    font=FONT,
                )
            c.create_text(x, h - 18, text=name, fill=C["text"], font=FONT)

    chart(parent, draw, height)


def candles(parent, rows, kind):
    data = rows[-86:]

    def draw(c, w, h):
        if not data:
            return
        price = kind in ("日 K", "周 K", "5 分钟")
        values = [r["c"] if price else r.get(kind) for r in data]
        good = [n for n in values if n is not None]
        if not good:
            c.create_text(
                w / 2, h / 2, text="该区间暂无数据", font=FONT, fill=C["text"]
            )
            return
        hi = max(r["h"] for r in data) if price else max(good + [0])
        lo = min(r["l"] for r in data) if price else min(good + [0])
        step = (w - 112) / len(data)
        x = lambda i: 84 + (i + 0.5) * step
        y = lambda v: 38 + (hi - v) * (h * 0.66 - 45) / max(0.0001, hi - lo)
        vhi = max(1, max(r["vol"] or 0 for r in data))
        for j in range(4):
            v = lo + (hi - lo) * j / 3
            c.create_line(78, y(v), w - 20, y(v), fill="#27313F")
            c.create_text(
                70, y(v), anchor="e", font=FONT, text=f"{v:,.2f}", fill=C["text_muted"]
            )
        for i, r in enumerate(data):
            color = ink(r["c"] - r["o"])
            a = x(i)
            if price:
                c.create_line(a, y(r["l"]), a, y(r["h"]), fill=color)
                c.create_rectangle(
                    a - step * 0.32,
                    y(r["o"]),
                    a + step * 0.32,
                    y(r["c"]),
                    fill=color,
                    outline=color,
                )
            elif values[i] != None:
                c.create_line(
                    a,
                    y(0),
                    a,
                    y(values[i]),
                    width=max(1, int(step * 0.6)),
                    fill=ink(values[i]),
                )
            c.create_line(
                a,
                h - 26,
                a,
                h - 26 - (r["vol"] or 0) / vhi * h * 0.19,
                width=max(1, int(step * 0.65)),
                fill=color,
            )
        c.create_text(
            12, h * 0.8, text="成交量", anchor="w", fill=C["text_muted"], font=FONT
        )
        for j in range(5):
            i = round(j * (len(data) - 1) / 4)
            c.create_text(
                x(i), h - 12, text=data[i]["day"][-5:], fill=C["text_muted"], font=FONT
            )

        def hover(e=None):
            c.delete("hover")
            i = (
                len(data) - 1
                if e is None
                else max(0, min(len(data) - 1, int((e.x - 84) / step)))
            )
            r = data[i]
            t = (
                r["day"]
                + "    "
                + (
                    "    ".join(n + f" {r[k]:.2f}" for n, k in zip("开高低收", "ohlc"))
                    if price
                    else f"{kind}  {values[i] if values[i] != None else '—'}"
                )
            )
            c.create_line(
                x(i), 33, x(i), h - 20, fill="#73829A", dash=(2, 4), tags="hover"
            )
            c.create_text(
                16,
                16,
                text=t + f"    量 {r['vol']:,.0f}",
                font=FONT,
                fill=C["text"],
                anchor="w",
                tags="hover",
            )

        c.bind("<Motion>", hover)
        hover()

    chart(parent, draw, 255, True)
