"""Media Manager: Details › Location — City, State and Country (IPTC + XMP-photoshop), typed or From GPS."""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QCompleter, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ..core.media import metadata_writable
from ..core.metadata import location_args
from .flowlayout import FlowLayout

FIELDS = (("city", "City"), ("state", "State"), ("country", "Country"))


class _Relay(QObject):
    found = Signal(object, int, int, str)  # [(path, (city, state, country))], no GPS, not found, problem


class LocationPanel(QWidget):
    def __init__(self, ctl) -> None:  # type: ignore[no-untyped-def]
        super().__init__()
        self.ctl = ctl
        self.items: list = []
        self.shown: dict[str, str | None] = {}  # field -> the selection's common value (None: they differ)
        layout = QVBoxLayout(self)
        # Saved places: one click fills all three (for photos without GPS); ＋ saves the one in the boxes;
        # right-click a place to remove it. (The phone has its own, beside Location in its Tags panel.)
        # They wrap onto more lines (in one row, many places pushed Details past the panel's right edge).
        # Cards (the user's approved mock-up): labels on the left, the places on top, the last-used first.
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)
        places_host = QWidget()
        self.places_row = FlowLayout(places_host, spacing=4)
        self.places_row.setContentsMargins(0, 0, 0, 0)
        grid.addWidget(self._muted("Places"), 0, 0, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(places_host, 0, 1)
        self._fill_places()
        self.edits: dict[str, QLineEdit] = {}
        for row, (key, title) in enumerate(FIELDS, start=1):
            grid.addWidget(self._muted(title), row, 0)
            edit = QLineEdit()
            edit.setToolTip(f"Type the {title.lower()}, then press Enter (for every selected photo)")
            edit.editingFinished.connect(lambda key=key: self._typed(key))
            grid.addWidget(edit, row, 1)
            self.edits[key] = edit
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        self.gps_btn = QPushButton("From GPS")
        self.gps_btn.setProperty("primary", True)  # blue, like Rename (the user's request)
        self.gps_btn.setToolTip("Look up where each selected photo was taken (asks OpenStreetMap for the place name)")
        self.gps_btn.clicked.connect(self.from_gps)
        clear = QPushButton("Clear")
        clear.setToolTip("Empty City, State and Country")
        clear.clicked.connect(self.clear)
        row.addWidget(self.gps_btn)
        row.addWidget(clear)
        row.addStretch(1)
        grid.addLayout(row, len(FIELDS) + 1, 1)
        layout.addLayout(grid)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setProperty("hint", True)
        self.note.setVisible(False)  # only while it says something (no empty gap under the buttons)
        layout.addWidget(self.note)
        self._relay = _Relay()
        self._relay.found.connect(self._found)

    @staticmethod
    def _muted(text: str) -> QLabel:
        label = QLabel(text)
        label.setProperty("hint", True)
        return label

    def _say(self, text: str) -> None:
        self.note.setText(text)
        self.note.setVisible(bool(text))

    # -- saved places --

    def _fill_places(self) -> None:
        while self.places_row.count():
            item = self.places_row.takeAt(0)
            if item.widget():
                item.widget().hide()  # (deleted a moment later: it showed beside its replacement meanwhile)
                item.widget().deleteLater()
        for place in self.ctl.settings.location_places:
            name = place.get("city") or place.get("state") or place.get("country") or "?"
            btn = QPushButton(name)
            btn.setProperty("chip", True)
            btn.setToolTip(", ".join(v for v in (place.get("city"), place.get("state"), place.get("country")) if v)
                           + "\n(right-click to remove)")
            btn.clicked.connect(lambda _c=False, p=place: self._use_place(p))
            btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            btn.customContextMenuRequested.connect(lambda _pos, p=place: self._remove_place(p))
            self.places_row.addWidget(btn)
        add = QPushButton("＋")
        add.setToolTip("Save the City, State and Country in the boxes as a place")
        add.setProperty("chip", True)
        add.clicked.connect(self._add_place)
        self.places_row.addWidget(add)

    def _use_place(self, place: dict) -> None:
        targets = self._targets()
        places = self.ctl.settings.location_places
        if targets and place in places and places[0] != place:  # the last-used place first (cards mock-up)
            places.remove(place)
            places.insert(0, place)
            self._places_changed()
        if targets:
            self.ctl.write_metadata([(i.path, location_args(i.path, place.get("city", ""), place.get("state", ""),
                                                            place.get("country", ""))) for i in targets],
                                    f"location {place.get('city') or place.get('state') or place.get('country')}")

    def _add_place(self) -> None:
        place = {k: self.edits[k].text().strip() for k, _t in FIELDS}
        if not any(place.values()):
            self._say("Fill in the City (or State / Country) first, then ＋ saves it as a place.")
            return
        if place not in self.ctl.settings.location_places:
            self.ctl.settings.location_places.insert(0, place)
            self._places_changed()
            self._fill_places()

    def _remove_place(self, place: dict) -> None:
        from PySide6.QtWidgets import QMessageBox

        name = place.get("city") or place.get("state") or place.get("country")
        if QMessageBox.question(self, "Remove place", f"Remove the “{name}” button?\n(Photos keep their location.)") \
                == QMessageBox.StandardButton.Yes:
            self.ctl.settings.location_places.remove(place)
            self._places_changed()
            self._fill_places()

    def _places_changed(self) -> None:
        """Saved now; to the phone through OneDrive (companion.json) within a minute."""
        import time

        self.ctl.settings.location_places_changed = int(time.time() * 1000)
        self.ctl.settings.save()
        self._fill_places()

    def _targets(self) -> list:
        return [i for i in self.items if metadata_writable(i.path)]

    def refresh(self, items: list) -> None:
        self.items = items
        metas = [i.meta for i in items if i.meta]
        for key, edit in self.edits.items():
            values = {getattr(m, key) for m in metas}
            value = next(iter(values)) if len(values) == 1 else None
            self.shown[key] = value
            edit.blockSignals(True)
            edit.setText(value or "")
            edit.setPlaceholderText("Different" if value is None and metas else "")
            edit.blockSignals(False)
            # places used before (in this folder) offered while typing
            model = getattr(self.ctl, "model", None)
            used = sorted({getattr(i.meta, key) for i in getattr(model, "all_items", []) if i.meta and getattr(i.meta, key)})
            completer = QCompleter(used, edit)
            completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            edit.setCompleter(completer)
        self.setEnabled(bool(getattr(self.ctl, "exiftool_ok", True)) and bool(self._targets()))

    def _typed(self, key: str) -> None:
        text = self.edits[key].text().strip()
        before = self.shown.get(key)
        if text == (before or "") and before is not None:
            return
        if before is None and not text:  # they differ, and nothing was typed: leave them
            return
        targets = self._targets()
        if targets:
            self.shown[key] = text
            self.ctl.write_metadata([(i.path, location_args(i.path, **{key: text})) for i in targets],
                                    f"{key} {'set' if text else 'cleared'}")

    def clear(self) -> None:
        targets = self._targets()
        if targets:
            self.ctl.write_metadata([(i.path, location_args(i.path, "", "", "")) for i in targets], "location cleared")

    def from_gps(self) -> None:
        targets = self._targets()
        with_gps = [(i.path, i.meta.gps) for i in targets if i.meta and i.meta.gps]
        no_gps = len(targets) - len(with_gps)
        if not with_gps:
            self._say("None of these has a GPS position." if targets else "")
            return
        self.gps_btn.setEnabled(False)
        self._say(f"Looking up {len(with_gps)} place{'s' if len(with_gps) != 1 else ''}…")
        relay = self._relay

        def work() -> None:
            from ..core import places

            found, missing, problem = [], 0, ""
            for path, (lat, lon) in with_gps:
                try:
                    place = places.lookup(lat, lon)
                except Exception as exc:  # noqa: BLE001 - no connection, OpenStreetMap down…
                    problem = f"Couldn't reach OpenStreetMap: {exc}"
                    break
                if place:
                    found.append((path, place))
                else:
                    missing += 1
            try:
                relay.found.emit(found, no_gps, missing, problem)
            except RuntimeError:  # closed meanwhile
                pass

        threading.Thread(target=work, daemon=True).start()

    def _found(self, found: list, no_gps: int, missing: int, problem: str) -> None:
        self.gps_btn.setEnabled(True)
        if found:
            self.ctl.write_metadata([(path, location_args(path, *place)) for path, place in found], "location from GPS")
        parts = [f"Found {len(found)}"] if found else []
        if no_gps:
            parts.append(f"{no_gps} without a GPS position")
        if missing:
            parts.append(f"{missing} with no place found")
        self._say(problem or ", ".join(parts) + ".")
