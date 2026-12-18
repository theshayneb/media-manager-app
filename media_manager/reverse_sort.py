"""Photos' ↑↓ next to Sort (the user's request, approved mock-up): the sort reversed — newest first, Z → A,
biggest first — and the groups too (the newest week at the top). Kept in Media Manager's settings (sort_reverse);
a label view keeps its own (view["reverse"], photo_views)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QToolButton

from . import icons
from .card_tools import CHECKED

TIP = "Reverse the sort: newest first, Z → A, biggest first (groups too)"


class ReverseSort:
    def __init__(self, photos, media) -> None:  # type: ignore[no-untyped-def]
        self.photos, self.media = photos, media
        self.views = None  # PhotoViews (set by the shell): a view open keeps its own
        self.button = QToolButton()
        self.button.setCheckable(True)
        self.button.setToolTip(TIP)
        self.button.setStyleSheet(CHECKED)
        self.button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        icons.put(self.button, "sort")
        photos.reverse_button = self.button  # (bars.photo_bar puts it after the Sort box)
        photos.reverse_sort = self  # (label views show their own)
        self.show(bool(media.sort_reverse))
        self.button.toggled.connect(self._toggled)

    def show(self, on: bool) -> None:
        """Show on/off and sort so, without saving (a label view's own, or the folders' again)."""
        self.button.blockSignals(True)
        self.button.setChecked(on)
        self.button.blockSignals(False)
        self.photos.model.reverse = on

    def _toggled(self, on: bool) -> None:
        active = getattr(self.views, "active", None)
        if active is not None:
            active["reverse"] = on  # the view's own
        else:
            self.media.sort_reverse = on
        self.media.save()
        self.photos.model.reverse = on
        self.photos.regroup()
