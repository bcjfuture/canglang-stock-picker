from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

from .theme import COLORS, FONTS


def change_color(value: object) -> str | None:
    """A-share convention: red for up, green for down; flat stays plain."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number == 0:
        return None
    return COLORS["danger"] if number > 0 else COLORS["success"]


class ColoredCells:
    """Colored text laid over single cells; ttk.Treeview only colors whole rows."""

    def __init__(self, tree: ttk.Treeview, *, on_double=None) -> None:
        self.tree = tree
        self.on_double = on_double
        self.cells: dict[tuple[str, str], tk.Label] = {}
        for sequence in ("<Configure>", "<Map>", "<B1-Motion>", "<ButtonRelease-1>", "<<TreeviewSelect>>"):
            tree.bind(sequence, self.sync, add="+")

    def follow(self, bar):
        """Scroll command that moves the scrollbar and the overlaid cells together."""
        def update(first, last):
            bar.set(first, last)
            self.sync()
        return update

    def clear(self) -> None:
        for label in self.cells.values():
            label.destroy()
        self.cells.clear()

    def add(
        self,
        item_id: str,
        column: str,
        text: str,
        color: str | None,
        *,
        anchor: str,
        font=None,
    ) -> None:
        if color is None:
            return
        label = tk.Label(
            self.tree,
            text=text,
            fg=color,
            font=font or FONTS["table_num"],
            anchor=anchor,
            padx=8,
            bd=0,
        )
        label.bind("<Button-1>", lambda _event: self._select(item_id))
        if self.on_double:
            label.bind("<Double-1>", self.on_double)
        label.bind(
            "<MouseWheel>",
            lambda event: self.tree.yview_scroll(-1 if event.delta > 0 else 1, "units"),
        )
        self.cells[(item_id, column)] = label

    def refresh(self) -> None:
        """Place cells once the table has laid out its new rows."""
        self.tree.after_idle(self.sync)
        self.tree.after(60, self.sync)

    def _select(self, item_id: str) -> None:
        self.tree.selection_set(item_id)
        self.tree.focus(item_id)

    def sync(self, _event=None) -> None:
        selected = set(self.tree.selection())
        tree_w = self.tree.winfo_width()
        tree_h = self.tree.winfo_height()
        for (item_id, column), label in self.cells.items():
            box = self.tree.bbox(item_id, column)
            # 跳过未渲染、超出水平可视区或底部仅露出一半的行，防止覆盖滚动条
            if (
                not box
                or box[0] < 0
                or (tree_w > 0 and box[0] + box[2] > tree_w)
                or (tree_h > 0 and box[1] + box[3] > tree_h)
            ):
                label.place_forget()
                continue
            if item_id in selected:
                background = COLORS["nav_active"]
            elif "even" in self.tree.item(item_id, "tags"):
                background = COLORS["card"]
            else:
                background = COLORS["row_alt"]
            label.configure(bg=background)
            x, y, width, height = box
            label.place(x=x, y=y, width=width, height=height)
