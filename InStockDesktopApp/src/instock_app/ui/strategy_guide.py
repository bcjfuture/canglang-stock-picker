"""Short homepage descriptions keyed by the four actual picker configurations."""
import customtkinter as ctk

from ..settings import STRATEGIES
from .theme import COLORS as C, FONTS as F, card


GUIDES = {
    "all_market": (
        "#72B6FF", "低估值", "筛选破净且盈利的公司，\n用近三年最低 ROE 检验估值。",
        "股价低于每股净资产时，先看公司过去的盈利能否支持当前估值。",
        [
            ("准入", "市净率在 0 和 1 之间，市盈率为正，最近三个完整年度有已披露的净资产收益率。"),
            ("排序", "用三年中最低的 ROE 计算市赚率，要求市赚率低于 1。优先选择低风险档，同档由低到高排序。"),
            ("风险", "单一行业最多 4 只。低估值也可能源于盈利下滑，需核对现金流和负债。"),
        ]),
    "tech_attack": (
        "#BDA2FF", "科技质量", "从科技股中找波动较低、\n近期回调且不过热的标的。",
        "科技行业和概念决定候选范围，命中更多概念不会额外加分。",
        [
            ("准入", "覆盖半导体、软件、通信设备等科技方向。要求行情完整、流动性达标，综合评分至少 55 分。"),
            ("排序", "考察波动、均线偏离、短期回调和异常放量，结合 ROE、利润增长、经营现金流等质量指标。"),
            ("风险", "高波动和过热会降低得分。主力资金流仅作展示，严格达标的股票不足 20 只时不补齐。"),
        ]),
    "rebound_trend": (
        "#52D4BA", "回撤企稳", "近 20 日回撤至少 5%，\n低点企稳后站上 10 日线。",
        "关注回撤后重新站稳的股票，限制反弹幅度，减少追高。",
        [
            ("准入", "此前 20 日回撤至少 5%，近 3 日低点不低于此前 5 日低点，并站上 10 日均线。"),
            ("筛选", "现价距离 20 日低点不超过 15%，评分至少 45 分。候选不足时不降低门槛。"),
            ("风险", "反弹也可能很快结束。重点复核低点是否再次下移，以及波动和换手是否异常。"),
        ]),
    "zhengxi_prosperity": (
        "#F2BC6B", "景气修复", "先筛行业景气，再观察\n低 ROE 公司盈利修复迹象。",
        "依据公开方法构建的量化规则，不代表郑希本人的观点或持仓。",
        [
            ("准入", "至少 40 日历史。严格入选要求总分至少 70 分，行业景气至少 28 分，修复指标至少 15 分。"),
            ("排序", "行业景气占 40 分，ROE 修复线索 25 分，行业内质量 15 分，流动性和估值时机各 10 分。"),
            ("风险", "严格入选不足时会列出补位候选。修复指标仅是线索，仍需后续财报验证。"),
        ]),
}


def guide_row(parent, open_account):
    row = ctk.CTkFrame(parent, fg_color="transparent")
    row.pack(fill="x", pady=(5, 3))
    for i, (key, spec) in enumerate(STRATEGIES.items()):
        color, category, summary, _, _ = GUIDES[key]
        row.grid_columnconfigure(i, weight=1, uniform="guides")
        box = card(row)
        box.grid(row=0, column=i, sticky="nsew", padx=(0, 7 if i < 3 else 0))
        head = ctk.CTkLabel(box, text=spec.title + "   ›", font=F["body_bold"],
                            text_color=color, height=22, anchor="w")
        head.pack(fill="x", padx=12, pady=(7, 1))
        caption = ctk.CTkLabel(box, text=summary, font=F["body"], text_color=C["text_secondary"],
                               height=39, anchor="w", justify="left")
        caption.pack(fill="x", padx=12, pady=(0, 8))
        for widget in (box, head, caption):
            widget.configure(cursor="hand2")
            widget.bind("<Button-1>", lambda e, k=key: show_guide(parent, k, open_account))
    return row


def show_guide(parent, key, open_account):
    old = getattr(parent, "strategy_dialog", None)
    if old is not None and old.winfo_exists():
        old.destroy()
    title = STRATEGIES[key].title
    color, category, _, intro, items = GUIDES[key]
    dialog = ctk.CTkToplevel(parent, fg_color=C["content_bg"])
    parent.strategy_dialog = dialog
    dialog.title("策略介绍 · " + title)
    root = parent.winfo_toplevel()
    dialog.transient(root)
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    def paragraph(message, font, tint, gap):
        ctk.CTkLabel(dialog, text=message, font=F[font], text_color=tint, wraplength=480,
                     anchor="w", justify="left", width=482).pack(fill="x", padx=24, pady=(gap, 0))
    paragraph(title + "   /   " + category, "section_title", color, 18)
    paragraph(intro, "body", C["text_secondary"], 5)
    for label, text in items:
        paragraph(label, "body_bold", color, 12)
        paragraph(text, "body", C["text"], 1)
    def visit():
        dialog.destroy()
        open_account(title)
    actions = ctk.CTkFrame(dialog, fg_color="transparent")
    actions.pack(fill="x", padx=24, pady=20)
    ctk.CTkButton(actions, text="查看模拟持仓", command=visit, font=F["body_bold"]).pack(side="right")
    ctk.CTkButton(actions, text="关闭", command=dialog.destroy, width=80,
                  fg_color=C["card_hover"], font=F["body"]).pack(side="left")
    dialog.update_idletasks()
    x = root.winfo_rootx() + (root.winfo_width()-dialog.winfo_reqwidth())//2
    y = root.winfo_rooty() + (root.winfo_height()-dialog.winfo_reqheight())//2
    dialog.geometry(f"+{max(0,x)}+{max(0,y)}")
    return dialog
