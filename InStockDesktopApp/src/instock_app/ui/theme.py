from __future__ import annotations

from pathlib import Path

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont


COLORS = {
    "app_bg": "#0B0E13",
    "content_bg": "#0B0E13",
    "sidebar": "#0E1219",
    "card": "#121720",
    "card_hover": "#1D2533",
    "card_alt": "#161C27",
    "primary": "#2F7DD8",
    "primary_hover": "#2568B8",
    "accent": "#4CC9D0",
    "success": "#2EBD85",
    "danger": "#F25C66",
    "warning": "#E5A93C",
    "text": "#ECEFF4",
    "text_secondary": "#C4CEDD",
    "text_muted": "#7C889C",
    "text_dim": "#4E5A6E",
    "border": "#222B3A",
    "border_subtle": "#1A2230",
    "nav_active": "#162436",
    "segment_active": "#222E40",
    "segment_hover": "#29374C",
    "terminal": "#090C11",
    "row_alt": "#0F141C",
    "pill_neutral_bg": "#181F2B",
    "pill_primary_bg": "#13283B",
    "pill_success_bg": "#112A22",
    "pill_warning_bg": "#2B2313",
    "pill_danger_bg": "#2E161D",
    "danger_soft_hover": "#421E29",
    "danger_soft_border": "#5A2736",
    "warning_soft_border": "#4A3818",
}

FONTS = {
    "brand": ("KaiTi", 30),
    "brand_sub": ("Microsoft YaHei UI", 10),
    "page_title": ("Microsoft YaHei UI", 20, "bold"),
    "section_title": ("Microsoft YaHei UI", 17, "bold"),
    "card_title": ("Microsoft YaHei UI", 13, "bold"),
    "metric": ("Bahnschrift", 24, "bold"),
    "metric_sm": ("Bahnschrift", 15, "bold"),
    "body": ("Microsoft YaHei UI", 13),
    "body_bold": ("Microsoft YaHei UI", 13, "bold"),
    "table": ("Microsoft YaHei UI", 12),
    "table_num": ("Consolas", 11),
    "table_heading": ("Microsoft YaHei UI", 11, "bold"),
    "small": ("Microsoft YaHei UI", 11),
    "micro": ("Microsoft YaHei UI", 10),
    "mono": ("Consolas", 11),
}


_FLUENT_ICON_FONT = Path(r"C:\Windows\Fonts\SegoeIcons.ttf")
ICON_FONT = _FLUENT_ICON_FONT if _FLUENT_ICON_FONT.exists() else Path(r"C:\Windows\Fonts\segmdl2.ttf")


def icon_image(glyph: str, color: str, size: int = 18) -> ctk.CTkImage | None:
    """Line icon from the Windows icon font, at a fixed size so labels align."""
    if not ICON_FONT.exists():
        return None
    scale = 4
    canvas = size * scale
    image = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(ICON_FONT), int(canvas * 0.9))
    left, top, right, bottom = draw.textbbox((0, 0), glyph, font=font)
    draw.text(((canvas - right - left) / 2, (canvas - bottom - top) / 2), glyph, font=font, fill=color)
    return ctk.CTkImage(light_image=image, dark_image=image, size=(size, size))


def card(parent, **kwargs) -> ctk.CTkFrame:
    options = {
        "fg_color": COLORS["card"],
        "corner_radius": 10,
        "border_width": 1,
        "border_color": COLORS["border"],
    }
    options.update(kwargs)
    return ctk.CTkFrame(parent, **options)


def status_pill(parent, text: str, tone: str = "neutral", **kwargs) -> ctk.CTkLabel:
    tone_colors = {
        "neutral": (COLORS["pill_neutral_bg"], COLORS["text_muted"]),
        "primary": (COLORS["pill_primary_bg"], COLORS["accent"]),
        "success": (COLORS["pill_success_bg"], COLORS["success"]),
        "warning": (COLORS["pill_warning_bg"], COLORS["warning"]),
        "danger": (COLORS["pill_danger_bg"], COLORS["danger"]),
    }
    background, foreground = tone_colors.get(tone, tone_colors["neutral"])
    options = {
        "text": text,
        "fg_color": background,
        "text_color": foreground,
        "corner_radius": 6,
        "font": FONTS["small"],
        "height": 24,
        "padx": 9,
    }
    options.update(kwargs)
    return ctk.CTkLabel(parent, **options)


def tag_chip(parent, text: str, tone: str = "neutral", **kwargs) -> ctk.CTkLabel:
    """紧凑因子胶囊标签，用于选股详情拆解与维度归类。"""
    tone_styles = {
        "neutral": (COLORS["card_alt"], COLORS["text_secondary"], COLORS["border"]),
        "primary": (COLORS["pill_primary_bg"], COLORS["accent"], "#1C3C56"),
        "success": (COLORS["pill_success_bg"], COLORS["success"], "#1B4739"),
        "warning": (COLORS["pill_warning_bg"], COLORS["warning"], COLORS["warning_soft_border"]),
        "danger": (COLORS["pill_danger_bg"], COLORS["danger"], COLORS["danger_soft_border"]),
    }
    bg, fg, border = tone_styles.get(tone, tone_styles["neutral"])
    frame = ctk.CTkFrame(
        parent,
        fg_color=bg,
        border_width=1,
        border_color=border,
        corner_radius=6,
    )
    options = {
        "text": text,
        "text_color": fg,
        "font": FONTS["small"],
        "height": 22,
        "padx": 8,
        "pady": 2,
    }
    options.update(kwargs)
    ctk.CTkLabel(frame, **options).pack()
    return frame


def primary_button(parent, text: str, command, **kwargs) -> ctk.CTkButton:
    options = {
        "text": text,
        "command": command,
        "fg_color": COLORS["primary"],
        "hover_color": COLORS["primary_hover"],
        "text_color": "#FFFFFF",
        "corner_radius": 8,
        "height": 36,
        "font": FONTS["body_bold"],
    }
    options.update(kwargs)
    return ctk.CTkButton(parent, **options)


def secondary_button(parent, text: str, command, **kwargs) -> ctk.CTkButton:
    options = {
        "text": text,
        "command": command,
        "fg_color": COLORS["card_alt"],
        "hover_color": COLORS["card_hover"],
        "border_width": 1,
        "border_color": COLORS["border"],
        "text_color": COLORS["text_secondary"],
        "corner_radius": 8,
        "height": 36,
        "font": FONTS["body_bold"],
    }
    options.update(kwargs)
    return ctk.CTkButton(parent, **options)

def table_widths(tree, titles, minimums, rows=()):
    """Keep headers and stock data legible at the active Tk display scale."""
    from tkinter.font import Font

    heading = Font(root=tree, font=FONTS["table_heading"])
    body = Font(root=tree, font=FONTS["table"])
    widths = [max(w, heading.measure(str(title)) + 26)
              for w, title in zip(minimums, titles)]
    for i in range(len(widths)):
        # Exact metrics on ordinary tables; avoid per-cell calls on huge history lists.
        cells = {str(row[i]) for row in rows if len(row)>i and row[i] is not None}
        if len(cells)>160:
            cells=sorted(cells,key=lambda x:len(x.encode("gb18030")),reverse=True)[:32]
        if cells:
            widths[i]=max(widths[i],max(body.measure(v) for v in cells)+20)
    return widths
