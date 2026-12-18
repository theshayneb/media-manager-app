"""Show or hide a table's columns (the user's request, for every section): right-click the column titles, or
⚙ › Columns. The first column (the name) always shows. Which are hidden is kept by name in a settings list."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu, QTableWidget


class Columns:
    def __init__(self, table: QTableWidget, names: list[str], hidden: Callable[[], list[str]],
                 save: Callable[[list[str]], None]) -> None:
        self.table, self.names, self.hidden, self.save = table, names, hidden, save
        header = table.horizontalHeader()
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header.customContextMenuRequested.connect(
            lambda pos: self.menu().exec(header.viewport().mapToGlobal(pos)))
        self.apply()

    def menu(self, menu: QMenu | None = None) -> QMenu:
        """A tick for each column but the first; fills menu (⚙ › Columns) or a new one (the right-click)."""
        if menu is None:
            menu = QMenu("Columns", self.table)
            menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.clear()
        for name in self.names[1:]:
            action = menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(name not in self.hidden())
            action.toggled.connect(lambda on, n=name: self.show(n, on))
        return menu

    def show(self, name: str, on: bool) -> None:
        self.save([n for n in self.hidden() if n != name] + ([] if on else [name]))
        self.apply()

    def apply(self) -> None:
        hidden = self.hidden()
        for col, name in enumerate(self.names):
            self.table.setColumnHidden(col, col > 0 and name in hidden)

    def add_to(self, gear_menu: QMenu) -> None:
        columns = gear_menu.addMenu("Columns")
        columns.aboutToShow.connect(lambda: self.menu(columns))
