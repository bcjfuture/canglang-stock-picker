from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import tkinter as tk
from tkinter import messagebox, ttk

import customtkinter as ctk

from instock_app.settings import STRATEGIES
from .backtest_page import BacktestPage
from .lab_page import LabPage
from .consensus_page import ConsensusPage
from .dashboard_page import DashboardPage
from .data_page import DataPage
from .picker_page import PickerPage
from .sector_forecast_page import SectorForecastPage
from .system_page import SystemPage
from .studio import Studio, LocalStore, VIEWS
from .theme import COLORS, FONTS, icon_image, status_pill


WINDOW_SIZE = (1440, 900)
MINIMUM_WINDOW_SIZE = (1180, 720)
TITLE_BAR_ALLOWANCE = 60


def fit_window_size(
    area_width: int, area_height: int, scaling: float
) -> tuple[int, int]:
    """Largest default size (unscaled units) that fits the usable screen area."""
    width = min(WINDOW_SIZE[0], int(area_width / scaling))
    height = min(WINDOW_SIZE[1], int((area_height - TITLE_BAR_ALLOWANCE) / scaling))
    return width, height


def usable_screen_area(root) -> tuple[int, int, int, int]:
    """Left, top, width and height of the screen excluding the taskbar."""
    try:
        rect = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(
            48, 0, ctypes.byref(rect), 0
        ):  # SPI_GETWORKAREA
            return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top
    except (AttributeError, OSError):
        pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


class MainWindow:
    GROUPS = {
        "市场总览": ("首页", "市场情绪", "板块轮动"),
        "智能选股": (
            "多策略共振",
            "AI 概率",
            "选股中心",
            "三日共识",
            "五日共识",
            "板块预测",
        ),
        "个股研究": ("个股诊断", "自选与历史", "每日研报"),
        "策略与模拟": ("回测中心", "近期明细", "因子研究", "风险监测", "验证与持仓"),
        "本地服务": ("数据中心", "系统管理"),
    }
    PAGE_NAMES = tuple(n for names in GROUPS.values() for n in names)
    PAGE_META = {
        "首页": ("市场总览", "点击策略卡片查看选股规则，点击表格查看模拟持仓", "\ue80f"),
        "数据中心": ("数据中心", "更新行情、资金流与策略数据", "\ue895"),
        "选股中心": ("选股中心", "双击诊断 · Ctrl+C 复制股票代码", "\ue71c"),
        "三日共识": (
            "三日共识",
            "查看最近3个交易日的三策略重复入选排行（不含全市场精选）",
            "\ue161",
        ),
        "五日共识": (
            "五日共识",
            "查看最近5个交易日的三策略重复入选排行（不含全市场精选）",
            "\ue8c0",
        ),
        "板块预测": ("板块预测", "预测未来5个交易日的行业与概念热点", "\ueca5"),
        "回测中心": ("回测中心", "模拟账户表现与榜单对照", "\ue9d2"),
        "验证与持仓": ("验证与持仓", "存档信号 · 排名验证与独立模拟账户", "\ue9d2"),
        "市场情绪": ("市场情绪", "赚钱效应与市场环境检验", "\ue9d9"),
        "板块轮动": ("板块轮动", "行业资金流与阶段跟踪", "\ueca5"),
        "多策略共振": ("多策略共振", "同日榜单交叉验证", "\ue8ab"),
        "AI 概率": ("AI 概率", "独立模型 · 仅供研究", "\ue9d2"),
        "个股诊断": ("个股诊断", "价量、估值与入选记录", "\ue721"),
        "自选与历史": ("自选与历史", "本机自选与历史信号", "\ue734"),
        "每日研报": ("每日研报", "收盘后自动汇总", "\ue8a5"),
        "近期明细": ("近期明细", "双击股票打开诊断", "\ue8bc"),
        "因子研究": ("因子研究", "八因子与滚动权重检验", "\ue9d2"),
        "风险监测": ("风险监测", "模拟仓位与情景测算", "\ue7ba"),
        "系统管理": ("系统管理", "管理本地服务与日志", "\ue713"),
    }

    def __init__(self, root: tk.Tk, controller) -> None:
        self.root = root
        self.controller = controller
        self.active_page = ""
        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        self.nav_indicators: dict[str, ctk.CTkFrame] = {}
        self.nav_icons: dict[str, tuple] = {}

        ctk.set_appearance_mode("dark")
        self.root.title("沧浪之水智能选股 3.2")
        self._fit_to_screen()
        self.root.configure(bg=COLORS["app_bg"])
        icon = controller.paths.install_root / "app.ico"
        if icon.exists():
            # CustomTkinter sets its own icon shortly after start-up.
            self.root.after(400, lambda: self.root.iconbitmap(str(icon)))
        self._configure_ttk_style()

        self.shell = ctk.CTkFrame(root, fg_color=COLORS["app_bg"], corner_radius=0)
        self.shell.pack(fill="both", expand=True)
        self.shell.grid_rowconfigure(0, weight=1)
        self.shell.grid_columnconfigure(2, weight=1)

        self.sidebar = ctk.CTkFrame(
            self.shell, width=216, corner_radius=0, fg_color=COLORS["sidebar"]
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self._build_sidebar()

        ctk.CTkFrame(
            self.shell, width=1, corner_radius=0, fg_color=COLORS["border_subtle"]
        ).grid(row=0, column=1, sticky="ns")

        self.workspace = ctk.CTkFrame(
            self.shell, fg_color=COLORS["content_bg"], corner_radius=0
        )
        self.workspace.grid(row=0, column=2, sticky="nsew")
        self.workspace.grid_rowconfigure(2, weight=1)
        self.workspace.grid_columnconfigure(0, weight=1)

        self.data_date_text = tk.StringVar(value="数据 —")
        self.service_text = tk.StringVar(value="● 服务检查中")
        self.task_text = tk.StringVar(value="任务空闲")
        self.page_title_text = tk.StringVar(value="工作台")
        self.page_subtitle_text = tk.StringVar(value="今日概览与快捷操作")
        self._build_topbar()

        ctk.CTkFrame(
            self.workspace, height=1, corner_radius=0, fg_color=COLORS["border_subtle"]
        ).grid(row=1, column=0, sticky="ew")

        self.container = ctk.CTkFrame(
            self.workspace, fg_color=COLORS["content_bg"], corner_radius=0
        )
        self.container.grid(row=2, column=0, sticky="nsew")
        self.container.grid_rowconfigure(0, weight=1)
        self.container.grid_columnconfigure(0, weight=1)

        self.pages = {
            "数据中心": DataPage(self.container, controller),
            "选股中心": PickerPage(self.container, controller),
            "三日共识": ConsensusPage(self.container, controller, day_limit=3),
            "五日共识": ConsensusPage(self.container, controller, day_limit=5),
            "板块预测": SectorForecastPage(self.container, controller),
            "近期明细": BacktestPage(self.container, controller),
            "验证与持仓": LabPage(self.container, controller),
            "系统管理": SystemPage(self.container, controller),
        }
        store = LocalStore(controller.paths.data_dir)
        self.pages.update(
            {name: Studio(self.container, self, store, name) for name in VIEWS}
        )
        for page in self.pages.values():
            page.grid(row=0, column=0, sticky="nsew")

        stock = self.pages["个股诊断"]

        def visit(page, field):
            chosen = page.tree.selection()
            if not chosen:
                return
            code = getattr(page, field).get(chosen[0], {}).get("code")
            if code:
                stock.open(code)

        pick = self.pages["选股中心"]
        pick.tree.bind("<Control-c>", pick.copy_code)
        pick.tree.bind("<Double-1>", lambda e: visit(pick, "visible_rows_by_item"))
        pick.change_cells.on_double = lambda e: visit(pick, "visible_rows_by_item")
        for key in ("三日共识", "五日共识"):
            c = self.pages[key]
            c.tree.bind("<Double-1>", lambda e, page=c: visit(page, "rows_by_item"))
        detail = self.pages["近期明细"]

        def detail_open(e):
            item = detail.tree.identify_row(e.y)
            if item:
                stock.open(detail.tree.set(item, "code"))

        detail.tree.bind("<Double-1>", detail_open)
        self.pages["验证与持仓"].open_stock = stock.open
        self.root.report_callback_exception = self._report_callback_exception
        self.pages["选股中心"].load_latest()
        self.show_page("首页")
        controller.set_observers(self.enqueue_event, self.enqueue_done)
        self._schedule_data_date_refresh()

    def _fit_to_screen(self) -> None:
        left, top, area_width, area_height = usable_screen_area(self.root)
        scaling = self.root._get_window_scaling()
        width, height = fit_window_size(area_width, area_height, scaling)
        self.root.minsize(
            min(MINIMUM_WINDOW_SIZE[0], width), min(MINIMUM_WINDOW_SIZE[1], height)
        )
        x = left + max(0, (area_width - round(width * scaling)) // 2)
        self.root.geometry(f"{width}x{height}+{x}+{top}")

    @property
    def page_names(self) -> tuple[str, ...]:
        return tuple(self.pages)

    def _build_sidebar(self) -> None:
        self.sidebar.grid_rowconfigure(2, weight=1)
        self.sidebar.grid_columnconfigure(0, weight=1)

        brand_box = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand_box.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 10))
        ctk.CTkLabel(
            brand_box,
            text="沧浪之水",
            font=FONTS["brand"],
            text_color=COLORS["text"],
        ).pack(anchor="w")
        ctk.CTkLabel(
            brand_box,
            text="量化投研终端",
            font=FONTS["brand_sub"],
            text_color=COLORS["text_dim"],
            height=16,
        ).pack(anchor="w", pady=(1, 0))

        ctk.CTkFrame(
            self.sidebar, height=1, corner_radius=0, fg_color=COLORS["border_subtle"]
        ).grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))

        nav = ctk.CTkScrollableFrame(
            self.sidebar,
            fg_color="transparent",
            width=188,
            corner_radius=0,
            scrollbar_button_color=COLORS["border"],
            scrollbar_button_hover_color=COLORS["primary"],
        )
        nav.grid(row=2, column=0, sticky="nsew", padx=(8, 0))
        for group_idx, (title, items) in enumerate(self.GROUPS.items()):
            ctk.CTkLabel(
                nav,
                text=title,
                font=FONTS["micro"],
                text_color=COLORS["text_dim"],
                height=18,
            ).pack(anchor="w", padx=12, pady=(4 if group_idx == 0 else 12, 3))
            for name in items:
                glyph = self.PAGE_META[name][-1]
                self.nav_icons[name] = (
                    icon_image(glyph, COLORS["text_muted"], 15),
                    icon_image(glyph, COLORS["accent"], 15),
                )
                row_frame = ctk.CTkFrame(nav, fg_color="transparent", height=32)
                row_frame.pack(fill="x", pady=1, padx=(0, 6))
                row_frame.grid_columnconfigure(1, weight=1)
                indicator = ctk.CTkFrame(
                    row_frame,
                    width=3,
                    height=18,
                    corner_radius=2,
                    fg_color="transparent",
                )
                indicator.grid(row=0, column=0, padx=(2, 4), pady=7)
                self.nav_indicators[name] = indicator
                button = ctk.CTkButton(
                    row_frame,
                    text=name,
                    image=self.nav_icons[name][0],
                    compound="left",
                    border_spacing=7,
                    command=lambda n=name: self.show_page(n),
                    fg_color="transparent",
                    hover_color=COLORS["card_hover"],
                    text_color=COLORS["text_muted"],
                    anchor="w",
                    corner_radius=6,
                    height=31,
                    font=FONTS["body_bold"],
                )
                button.grid(row=0, column=1, sticky="ew")
                self.nav_buttons[name] = button

        footer = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        footer.grid(row=3, column=0, sticky="ew", padx=18, pady=(6, 12))
        ctk.CTkLabel(
            footer,
            text="●",
            text_color=COLORS["success"],
            font=FONTS["micro"],
        ).pack(side="left", padx=(0, 6))
        ctk.CTkLabel(
            footer,
            text="本地研究 · v3.2",
            text_color=COLORS["text_dim"],
            font=FONTS["small"],
        ).pack(side="left")

    def _build_topbar(self) -> None:
        topbar = ctk.CTkFrame(
            self.workspace, height=64, fg_color=COLORS["content_bg"], corner_radius=0
        )
        topbar.grid(row=0, column=0, sticky="ew", padx=26, pady=(4, 4))
        topbar.grid_columnconfigure(1, weight=1)
        titles = ctk.CTkFrame(topbar, fg_color="transparent")
        titles.grid(row=0, column=0, sticky="w", pady=6)
        ctk.CTkLabel(
            titles,
            textvariable=self.page_title_text,
            text_color=COLORS["text"],
            font=FONTS["section_title"],
        ).pack(anchor="w")
        ctk.CTkLabel(
            titles,
            textvariable=self.page_subtitle_text,
            text_color=COLORS["text_muted"],
            font=FONTS["small"],
        ).pack(anchor="w")

        pills = ctk.CTkFrame(topbar, fg_color="transparent")
        pills.grid(row=0, column=2, sticky="e", pady=10)
        status_pill(pills, text="", textvariable=self.data_date_text, tone="neutral").pack(
            side="left", padx=4
        )
        self.service_pill = status_pill(
            pills, text="", textvariable=self.service_text, tone="neutral"
        )
        self.service_pill.pack(side="left", padx=4)
        self.task_pill = status_pill(
            pills, text="", textvariable=self.task_text, tone="neutral"
        )
        self.task_pill.pack(side="left", padx=4)

    def _configure_ttk_style(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        # One dark look for every table and scrollbar in the app.
        style.layout("Treeview", [("Treeview.treearea", {"sticky": "nsew"})])
        style.configure(
            "Treeview.Heading",
            bordercolor=COLORS["border"],
            lightcolor=COLORS["card_alt"],
            darkcolor=COLORS["card_alt"],
        )
        for orientation in ("Vertical", "Horizontal"):
            style.configure(
                f"{orientation}.TScrollbar",
                background="#263142",
                troughcolor=COLORS["card"],
                bordercolor=COLORS["card"],
                lightcolor="#263142",
                darkcolor="#263142",
                arrowcolor=COLORS["text_muted"],
                relief="flat",
                borderwidth=0,
            )
            style.map(
                f"{orientation}.TScrollbar",
                background=[("active", COLORS["primary"])],
                arrowcolor=[("active", COLORS["text"])],
            )
        style.configure("Content.TFrame", background=COLORS["content_bg"])
        style.configure("Card.TFrame", background=COLORS["card"])
        style.configure(
            "PageTitle.TLabel",
            background=COLORS["content_bg"],
            foreground=COLORS["text"],
            font=FONTS["page_title"],
        )
        style.configure(
            "SubTitle.TLabel",
            background=COLORS["content_bg"],
            foreground=COLORS["text_muted"],
            font=FONTS["body"],
        )
        style.configure(
            "CardTitle.TLabel",
            background=COLORS["card"],
            foreground=COLORS["text"],
            font=FONTS["card_title"],
        )
        style.configure(
            "Body.TLabel",
            background=COLORS["content_bg"],
            foreground=COLORS["text_muted"],
            font=FONTS["body"],
        )

    def show_page(self, name: str) -> None:
        if name not in self.pages:
            raise KeyError(name)
        self.active_page = name
        title, subtitle, _icon = self.PAGE_META[name]
        self.page_title_text.set(title)
        self.page_subtitle_text.set(subtitle)
        for page_name, button in self.nav_buttons.items():
            active = page_name == name
            button.configure(
                fg_color=COLORS["nav_active"] if active else "transparent",
                text_color=COLORS["text"] if active else COLORS["text_muted"],
            )
            indicator = getattr(self, "nav_indicators", {}).get(page_name)
            if indicator is not None:
                indicator.configure(
                    fg_color=COLORS["accent"] if active else "transparent"
                )
            icons = getattr(self, "nav_icons", {}).get(page_name)
            if icons:
                button.configure(image=icons[1 if active else 0])
        page = self.pages[name]
        display_widget = getattr(page, "_parent_frame", page)
        display_widget.tkraise()
        if name in VIEWS:
            page.refresh()
        if name in {"系统管理", "验证与持仓"}:
            self.pages[name].refresh()
        if name in {"三日共识", "五日共识"}:
            self.pages[name].refresh()
        if name == "板块预测":
            self.pages[name].refresh()
        self._refresh_data_date()
        self._refresh_service_status()

    def _refresh_data_date(self) -> None:
        date_value = self.controller.latest_data_date()
        if date_value:
            self.data_date_text.set(f"数据 {date_value}")

    def _schedule_data_date_refresh(self) -> None:
        self._refresh_data_date()
        self.root.after(60_000, self._schedule_data_date_refresh)

    def _refresh_service_status(self) -> None:
        status = self.controller.runtime.status()
        if status.db_running:
            text = "● 数据库在线"
            if status.web_running:
                text = "● 全部服务在线"
            self.service_pill.configure(
                fg_color=COLORS["pill_success_bg"], text_color=COLORS["success"]
            )
        else:
            text = "● 数据库离线"
            self.service_pill.configure(
                fg_color=COLORS["pill_danger_bg"], text_color=COLORS["danger"]
            )
        self.service_text.set(text)

    def _refresh_dashboard(self) -> None:
        dashboard = getattr(self, "pages", {}).get("首页")
        if hasattr(dashboard, "refresh_status"):
            dashboard.refresh_status()

    def _report_callback_exception(self, exc_type, exc, traceback) -> None:
        """Button handlers raise for expected refusals; show them instead of dropping them."""
        if issubclass(exc_type, RuntimeError):
            messagebox.showinfo("暂时无法执行", str(exc))
            return
        logging.error("界面操作失败", exc_info=(exc_type, exc, traceback))
        messagebox.showerror("操作失败", str(exc))

    def enqueue_event(self, event) -> None:
        self.root.after(0, lambda: self.handle_event(event))

    def enqueue_done(self, result) -> None:
        self.root.after(0, lambda: self.handle_done(result))

    def handle_event(self, event) -> None:
        self.task_text.set(f"{event.progress}%  {event.message}")
        self.task_pill.configure(
            fg_color=COLORS["pill_primary_bg"], text_color=COLORS["accent"]
        )
        self.pages["数据中心"].handle_event(event)
        self.pages["板块预测"].handle_event(event)
        if (
            event.kind == "result"
            and event.payload.get("strategy") in STRATEGIES
            and isinstance(event.payload.get("rows"), list)
        ):
            picker = self.pages["选股中心"]
            if not event.payload.get("automatic"):
                picker.display_result(event.payload)
                self.show_page("选股中心")
            elif event.payload.get("strategy") == picker.selected_key():
                # Automatic runs refresh what is on screen but never move the user.
                picker.display_result(event.payload)
        if event.kind == "result" and event.payload.get("recent_backtest"):
            result = self.controller.load_backtest()
            if result:
                self.pages["回测中心"].display_result(result)
                if "近期明细" in self.pages:
                    self.pages["近期明细"].display_result(result)
                if getattr(self, "active_page", "") == "验证与持仓":
                    self.pages["验证与持仓"].refresh()
                elif (
                    not event.payload.get("automatic")
                    and getattr(self, "active_page", "") != "近期明细"
                ):
                    self.show_page("回测中心")
        if event.kind == "result" and event.payload.get("sector_forecast"):
            result = self.controller.load_sector_forecast()
            if result:
                self.pages["板块预测"].display_result(result)
                if not bool(event.payload.get("automatic")):
                    self.show_page("板块预测")
        if event.kind == "error":
            self.task_pill.configure(
                fg_color=COLORS["pill_danger_bg"], text_color=COLORS["danger"]
            )
            if not (
                event.payload.get("scope") == "sector_forecast"
                and event.payload.get("automatic")
            ):
                messagebox.showerror("任务失败", event.message)

    def handle_done(self, result) -> None:
        completed_kind = result.payload.get(
            "_completed_kind", self.controller.state.last_completed_kind
        )
        automatic = result.payload.get("_automatic", False)
        if completed_kind == "sector_forecast":
            self.pages["板块预测"].handle_done(result)
        if result.returncode == 0:
            self.task_text.set("任务已完成")
            self.task_pill.configure(
                fg_color=COLORS["pill_success_bg"], text_color=COLORS["success"]
            )
            if completed_kind == "picker":
                self.pages["三日共识"].refresh()
                self.pages["五日共识"].refresh()
            if completed_kind == "update":
                self._refresh_data_date()
                self._refresh_dashboard()
            if completed_kind == "backtest":
                backtest = self.controller.load_backtest()
                if backtest:
                    self.pages["回测中心"].display_result(backtest)
                    if "近期明细" in self.pages:
                        self.pages["近期明细"].display_result(backtest)
                    if automatic and self.active_page in VIEWS:
                        self.pages[self.active_page].refresh()
                    if getattr(self, "active_page", "") == "验证与持仓":
                        self.pages["验证与持仓"].refresh()
                    elif not automatic and self.active_page != "近期明细":
                        self.show_page("回测中心")
            if completed_kind == "sector_forecast":
                forecast = self.controller.load_sector_forecast()
                if forecast:
                    self.pages["板块预测"].display_result(forecast)
        else:
            self.task_text.set(f"任务失败 · 退出码 {result.returncode}")
            self.task_pill.configure(
                fg_color=COLORS["pill_danger_bg"], text_color=COLORS["danger"]
            )
        if result.payload.get("_pipeline_pending"):
            self.task_text.set("自动流程运行中 · 正在执行后续任务")
            self.task_pill.configure(
                fg_color=COLORS["pill_primary_bg"], text_color=COLORS["accent"]
            )
        if result.payload.get("_cancelled"):
            self.task_text.set("自动流程已取消")
