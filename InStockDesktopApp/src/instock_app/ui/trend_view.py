"""Interactive, local-only chart overlays for the stock diagnosis page."""

import tkinter as tk
import customtkinter as ctk

from ..trend import analyze, recent_pattern, valid_price
from ..patterns import detect
from ..outlook import diagnose
from ..direction import daily_outlook
from .atlas_charts import candles, FONT, ink
from .theme import COLORS as C, FONTS as F

GOLD, VIOLET, BLUE = "#F8C76A", "#BD9AFB", "#70AAFF"
TEAL, CORAL = "#48D9C3", "#FF927F"
SHAPE = "#F6A5E1"


class TrendView:
    def __init__(self, parent, rows, kind, settings):
        self.rows, self.kind, self.settings = rows, kind, settings
        self.end = len(rows)
        self.shape_index = 0
        self.bar = ctk.CTkFrame(parent, fg_color="transparent")
        self.bar.pack(fill="x", pady=(2, 4))
        self.controls = []
        for i, name in enumerate(("走势分析", "均线", "趋势通道", "支撑压力", "形态识别", "灵敏模式")):
            var = ctk.BooleanVar(value=settings.get(name, True))
            widget = ctk.CTkCheckBox if i else ctk.CTkSwitch
            btn = widget(self.bar, text=name, variable=var, width=68,
                         font=F["body_bold"] if not i else F["body"],
                         command=self.refresh, fg_color=C["primary"] if i else C["segment_active"],
                         **({"checkbox_width": 17, "checkbox_height": 17, "border_width": 2}
                            if i else {"progress_color": C["primary"]}))
            btn.pack(side="left", padx=(0, 10))
            self.controls.append((name, var, btn))
        self.latest = ctk.CTkButton(self.bar, text="回到最新", width=85, height=28,
                                    font=F["body_bold"], command=lambda: self.select(len(rows)))
        self.latest.pack(side="right")
        self.hint = ctk.CTkLabel(self.bar, font=F["small"], text_color=C["text_secondary"])
        self.hint.pack(side="left")
        self.body = ctk.CTkFrame(parent, fg_color="transparent")
        self.body.pack(fill="both", expand=True)
        self.refresh()

    def select(self, end):
        if end != self.end:
            self.end = end
            self.shape_index = 0
            self.refresh()

    def next_shape(self):
        self.shape_index = (self.shape_index + 1) % len(self.matches)
        self.refresh()

    def refresh(self):
        for name, var, _ in self.controls:
            self.settings[name] = var.get()
        active = self.settings["走势分析"]
        for name, _, btn in self.controls[1:]:
            enabled = active and (name != "灵敏模式" or self.settings["形态识别"])
            btn.configure(state="normal" if enabled else "disabled")
        for widget in self.body.winfo_children():
            widget.destroy()
        rows = self.rows[:self.end]
        if not rows or not all(map(valid_price, rows)):
            ctk.CTkLabel(self.body, text="行情缺失或价格异常，暂无法绘图", font=F["body"]).pack()
            self.latest.configure(state="disabled")
            self.hint.configure(text="")
            return
        past = self.end < len(self.rows)
        self.latest.configure(state="normal" if past else "disabled")
        hint = "回看 " + self.rows[self.end - 1]["day"] if past else "点击 K 线回看"
        self.hint.configure(text=hint + ("   ·   未复权" if self.kind != "5 分钟" else ""))
        self.result = analyze(rows) if active else None
        patterns = detect(rows, self.settings["灵敏模式"]) if active else []
        self.matches = patterns if self.settings["形态识别"] else []
        if self.shape_index >= len(self.matches):
            self.shape_index = 0
        self.shape = self.matches[self.shape_index] if self.matches else None
        self.visible = rows[-86:]
        partial = self.kind != "日 K" and not past
        self.outlook = None
        if active:
            self.outlook = daily_outlook(rows) if self.kind == "日 K" else diagnose(rows, patterns, partial)
        if self.shape:
            self.provisional = (self.kind != "日 K" and not past
                                and self.shape.event == len(self.visible)-1)
            self.status = "待收盘核实" if self.provisional else self.shape.status
            if self.shape.candidate:
                self.status = "候选 · 已越线" if self.shape.event is not None else "候选 · 形成中"
                if self.provisional:
                    self.status = "候选 · 待收盘"
        if active:
            self.summary(rows[-1])
        self.canvas = candles(self.body, rows, self.kind, self)

    def summary(self, last):
        panel = ctk.CTkFrame(self.body, fg_color=C["card"], width=252, corner_radius=9)
        panel.pack(side="right", fill="y", padx=(10, 0), pady=5)
        panel.pack_propagate(False)
        box = tk.Text(panel, bg=C["card"], wrap="char", relief="flat", cursor="arrow",
                       highlightthickness=0, borderwidth=0, takefocus=False)
        scroll = ctk.CTkScrollbar(panel, command=box.yview, width=12,
                                  button_color=C["border"])
        box.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y", padx=(0, 3), pady=8)
        box.pack(fill="both", expand=True, padx=(18, 7), pady=12)
        scale = self.bar._get_widget_scaling()

        def line(text, color=C["text"], font="body", pad=2):
            name, size, *style = F[font]
            tag = "p" + box.index("end")
            box.tag_configure(tag, font=(name, -round(size * scale), *style),
                              foreground=color, spacing1=round(pad * scale), spacing2=2)
            box.insert("end", text + "\n", tag)
            return tag

        def rule():
            line(" ", font="micro", pad=0)

        t = self.result
        line(self.kind + "  /  " + last["day"], C["text_secondary"], "small", 2)
        direction = self.outlook
        prefix = "未来 5 个交易日" if self.kind == "日 K" else "当前走势"
        line(prefix + " · " + direction.title,
             ink(direction.direction) if direction.direction else GOLD, "section_title", 4)
        if direction.mixed:
            line("信号有分歧", GOLD, "body_bold")
        line(direction.detail, C["text_secondary"])
        if self.kind == "日 K":
            line("按近 21 根日 K 估计，形态单独展示。", C["text_muted"], "small")
        if self.kind != "日 K" and self.end == len(self.rows):
            line("本期可能尚未收盘，方向为暂估。", GOLD, "small")
        rule()
        if self.shape:
            p = self.shape
            line(p.name + "  ·  " + self.status, SHAPE, "card_title", 6)
            levels, reason = p.description(self.visible)
            if p.candidate:
                if p.event is None:
                    watch = {1: "留意收盘能否跌破颈线。", -1: "留意收盘能否突破颈线。",
                             0: "等待收盘越过上沿或下沿。"}[p.side]
                else:
                    watch = "价格曾越线，形态仍属候选。"
                reason = watch + "候选不计入方向判断。"
            if self.provisional:
                reason = "最新周期可能尚未结束，暂不确认本次越线。"
            line(p.evidence(), C["text_secondary"])
            line(levels, C["text_secondary"], "body_bold")
            line(reason)
            if len(self.matches) > 1:
                tag = line(f"切换形态   {self.shape_index+1} / {len(self.matches)}   ›", BLUE, "body_bold")
                box.tag_bind(tag, "<Button-1>", lambda _: self.next_shape())
                box.tag_bind(tag, "<Enter>", lambda _: box.configure(cursor="hand2"))
                box.tag_bind(tag, "<Leave>", lambda _: box.configure(cursor="arrow"))
            rule()
        elif self.settings["形态识别"]:
            line("近期未识别到清晰形态", C["text_secondary"], "body", 4)
        if not t:
            line("趋势通道暂不判断", C["warning"], "card_title", 10)
            line("至少需要 12 根有效 K 线。波动不足或支撑与压力无法分开时不画趋势通道。")
            box.configure(state="disabled")
            return
        line(t.direction + "  ·  " + t.pattern, C["accent"], "card_title", 6)
        unit = {"日 K": "日", "周 K": "周", "5 分钟": "根"}[self.kind]
        drift = t.slope * (t.length - 1)
        line(f"前 {t.length} {unit}拟合线变化 {drift:+.2f} 元。", C["text_secondary"])
        position = (last["c"] - t.bottom) / (t.top - t.bottom)
        location = ("突破通道上沿" if position > 1 else "跌破通道下沿" if position < 0
                    else "靠近通道上沿" if position > .75 else "靠近通道下沿" if position < .25
                    else "处于通道中段")
        line("收盘" + location + "。" + recent_pattern(self.rows[self.end-3:self.end]))
        rule()
        for title, z, color in (("压力", t.resistance, CORAL), ("支撑", t.support, TEAL)):
            line(f"{title}    {z.label}", color, "body_bold")
        close = last["c"]
        if close > t.resistance.high:
            note = f"收盘高出压力上沿 {close - t.resistance.high:.2f} 元，回落至区内时需重新判断。"
        elif close < t.support.low:
            note = f"收盘低于支撑下沿 {t.support.low - close:.2f} 元，留意能否回到区内。"
        else:
            note = f"向上关注 {t.resistance.high:.2f}，向下关注 {t.support.low:.2f}，以收盘越过区间外沿为准。"
        line(note, C["text_secondary"], pad=5)
        rule()
        fast, slow = (t.averages[k][-1] for k in (5, 20))
        line(f"MA5     {fast:.2f}", GOLD, "body_bold")
        if slow is not None:
            line(f"MA20   {slow:.2f}", VIOLET, "body_bold")
            state = "高于" if fast > slow else "低于" if fast < slow else "等于"
            line(f"短均线{state}长均线，差 {abs(fast - slow):.2f} 元。")
        if t.volume_ratio is not None:
            line(f"成交量为前 5 {unit}均量的 {t.volume_ratio:.2f} 倍。")
        rule()
        line("蓝色虚线为回归通道，圆点标出关键区间的历史高低点。"
             if self.settings["趋势通道"] and self.settings["支撑压力"]
             else "通道按前期收盘价拟合，关键区间参考历史高低点。", C["text_muted"], "small")
        caution = "仅供复盘，历史命中率不代表未来表现。"
        line(caution, C["text_muted"], "small", 6)
        box.configure(state="disabled")

    def draw_shape(self, canvas, n, x, y):
        p = self.shape
        last = n - 1
        first = p.points[1 if p.side else 0][0]
        lines = [p.neckline] if p.side else [p.upper, p.lower]
        for edge in lines:
            canvas.create_line(x(first), y(edge.at(first)), x(last), y(edge.at(last)),
                               fill=SHAPE, width=2, dash=(6, 4), tags="neck")
        coords = [(x(i), y(price)) for i, price in p.points]
        if p.side:
            end = p.event if p.event is not None else last
            coords.append((x(end), y(self.visible[end]["c"])))
        for width, color in ((5, "#2A1F38"), (2, SHAPE)):
            canvas.create_line(*coords, width=width, fill=color, tags="shape")
        for a, b in coords:
            canvas.create_oval(a-4, b-4, a+4, b+4, fill=SHAPE, outline="#251B32",
                               width=1, tags="shape")
        if p.side and len(p.points) == 4:
            a, b = p.points[1], p.points[3]
            if x(b[0])-x(a[0]) > 65:
                for i, price in (a, b):
                    label = canvas.create_text(x(i), y(price)-p.side*16,
                                               text=f"{price:.2f}", font=FONT, fill=SHAPE,
                                               tags="shape")
                    bg = canvas.create_rectangle(*canvas.bbox(label), fill="#302238",
                                                 outline="", tags="shape")
                    canvas.tag_lower(bg, label)
        if p.event is not None:
            a, b = x(p.event), y(self.visible[p.event]["c"])
            canvas.create_oval(a-7, b-7, a+7, b+7, outline=SHAPE, width=2, tags="shape")
        levels = p.description(self.visible)[0]
        caption = f"{p.name}   ·   {self.status}      {levels}"
        canvas.create_text(84, canvas.winfo_height() * .71, text=caption, fill=SHAPE,
                           font=("Microsoft YaHei UI", 11, "bold"), anchor="w", tags="shape")

    def bands(self, canvas, n, x, y):
        if not self.settings["支撑压力"]:
            return
        left, right = x(max(-0.5, n - 51.5)), x(n - 0.5)
        for zone, bg in ((self.result.resistance, "#34232A"), (self.result.support, "#123035")):
            canvas.create_rectangle(left, y(zone.high), right, y(zone.low),
                                    fill=bg, outline="", tags="zone")

    def draw(self, canvas, n, x, y, close):
        t = self.result
        if self.settings["趋势通道"]:
            for bound in (t.bottom, t.top):
                canvas.create_line(x(n - 1 - t.length), y(bound - t.slope * t.length),
                                   x(n - 1), y(bound), width=2, fill=BLUE,
                                   dash=(7, 5), tags="channel")
        if self.settings["均线"]:
            for k, color in [(5, GOLD), (20, VIOLET)]:
                points = [(x(i), y(v)) for i, v in enumerate(t.averages[k][-n:]) if v is not None]
                if len(points) >= 2:
                    canvas.create_line(*points, fill=color, width=2, tags="ma")
        right = x(n - 0.5)
        marks = [(y(close), "收", close, C["text_secondary"], "#283447")]
        canvas.create_line(x(n-1), y(close), right, y(close), fill=C["text_secondary"])
        if self.settings["支撑压力"]:
            for title, zone, color, bg, key in [
                ("压", t.resistance, CORAL, "#43282C", "h"),
                ("撑", t.support, TEAL, "#123A3C", "l")
            ]:
                mid = (zone.high + zone.low) / 2
                marks.append((y(mid), title, mid, color, bg))
                canvas.create_line(x(max(-0.5, n - 51.5)), y(mid), right, y(mid),
                                   dash=(3, 5), fill=color, tags="level")
                for offset in zone.touches:
                    a = x(n - 1 + offset)
                    b = y(self.rows[self.end - 1 + offset][key])
                    canvas.create_oval(a-4, b-4, a+4, b+4, fill=C["card"], outline=color,
                                       width=2, tags="pivot")
        # Keep price flags distinct even if the last close sits inside a zone.
        previous = 22
        floor = canvas.winfo_height() * 0.69
        for i, (target, title, value, color, bg) in enumerate(sorted(marks)):
            cy = min(max(target, previous + 27), floor - 27 * (len(marks) - i - 1))
            previous = cy
            canvas.create_line(right, target, right + 12, cy, fill=color)
            canvas.create_rectangle(right+12, cy-12, right+106, cy+12,
                                    fill=bg, outline="", tags="flag")
            canvas.create_text(right+59, cy, text=f"{title}  {value:.2f}", font=FONT,
                               fill=color, tags="flag")
