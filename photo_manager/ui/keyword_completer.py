"""Media Manager: keywords suggested while typing in Details › Keywords (as the Location boxes suggest places):
every keyword in your keyword sets and on the photos in the folder. With several typed ("a, b"), the one being
typed is completed and the others are kept."""

from __future__ import annotations

from PySide6.QtCore import QStringListModel, Qt
from PySide6.QtWidgets import QCompleter


class KeywordCompleter(QCompleter):
    def __init__(self, parent=None) -> None:  # type: ignore[no-untyped-def]
        super().__init__(parent)
        self.setModel(QStringListModel([], self))
        self.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.setFilterMode(Qt.MatchFlag.MatchContains)
        self.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.setMaxVisibleItems(8)

    def set_words(self, words: list[str]) -> None:
        seen: dict[str, str] = {}
        for w in words:
            w = w.strip()
            if w and w.casefold() not in seen:
                seen[w.casefold()] = w
        self.model().setStringList(sorted(seen.values(), key=str.casefold))

    def splitPath(self, path: str) -> list[str]:  # noqa: N802 - only the keyword being typed
        return [path.split(",")[-1].strip()]

    def pathFromIndex(self, index) -> str:  # type: ignore[no-untyped-def]  # noqa: N802 - the others kept
        typed = self.widget().text() if self.widget() else ""
        before = typed.rsplit(",", 1)[0] + ", " if "," in typed else ""
        return before + str(index.data())
