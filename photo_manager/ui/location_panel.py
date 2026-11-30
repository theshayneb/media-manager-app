"""Media Manager: Details › Location — City, State and Country (IPTC + XMP-photoshop), typed or From GPS."""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QCompleter, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ..core.media import metadata_writable
from ..core.metadata import location_args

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
        grid = QGridLayout()
        self.edits: dict[str, QLineEdit] = {}
        for row, (key, title) in enumerate(FIELDS):
            grid.addWidget(QLabel(title), row, 0)
            edit = QLineEdit()
            edit.setToolTip(f"Type the {title.lower()}, then press Enter (for every selected photo)")
            edit.editingFinished.connect(lambda key=key: self._typed(key))
            grid.addWidget(edit, row, 1)
            self.edits[key] = edit
        layout.addLayout(grid)
        row = QHBoxLayout()
        self.gps_btn = QPushButton("From GPS")
        self.gps_btn.setToolTip("Look up where each selected photo was taken (asks OpenStreetMap for the place name)")
        self.gps_btn.clicked.connect(self.from_gps)
        clear = QPushButton("Clear")
        clear.setToolTip("Empty City, State and Country")
        clear.clicked.connect(self.clear)
        row.addWidget(self.gps_btn)
        row.addWidget(clear)
        row.addStretch(1)
        layout.addLayout(row)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setProperty("hint", True)
        layout.addWidget(self.note)
        self._relay = _Relay()
        self._relay.found.connect(self._found)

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
            self.note.setText("None of these has a GPS position." if targets else "")
            return
        self.gps_btn.setEnabled(False)
        self.note.setText(f"Looking up {len(with_gps)} place{'s' if len(with_gps) != 1 else ''}…")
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
        self.note.setText(problem or ", ".join(parts) + ".")
