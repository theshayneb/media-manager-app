"""Media Manager: what was read from each photo (dates, keywords, labels…), kept on disk.

Opening a folder used to put every photo in "No date taken" until ExifTool had read them all again, which takes a
while for a big folder (or one in OneDrive). Each photo's Meta is kept here with the file's size and modified time,
so a folder opens already sorted and grouped; ExifTool still reads it again in the background, and the grid only
changes if something did. A file whose size or time changed isn't taken from here.
"""

from __future__ import annotations

import dataclasses
import json
import os
from datetime import datetime
from pathlib import Path

from .metadata import Meta

_FIELDS = {f.name for f in dataclasses.fields(Meta)}


def _to_json(meta: Meta) -> dict:
    out = {}
    for name in _FIELDS:
        value = getattr(meta, name)
        if value in (None, "", 0, False, []) and name != "rating":
            continue  # defaults: kept small
        out[name] = {"$dt": value.isoformat()} if isinstance(value, datetime) else value
    return out


def _from_json(data: dict) -> Meta:
    values = {}
    for name, value in data.items():
        if name not in _FIELDS:
            continue  # a field from another version
        if isinstance(value, dict) and "$dt" in value:
            value = datetime.fromisoformat(value["$dt"])
        elif name == "gps" and isinstance(value, list):
            value = tuple(value)
        values[name] = value
    return Meta(**values)


class MetaCache:
    def __init__(self, file: Path | None) -> None:
        self.file = file
        self.entries: dict[str, list] = {}  # normcase path -> [size, mtime, meta as JSON]
        self.dirty = False
        if file is not None:
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                if isinstance(data, dict) and data.get("version") == 1:
                    self.entries = data.get("photos", {})
            except (OSError, ValueError):
                pass

    def get(self, path: str, size: int, mtime: float) -> Meta | None:
        entry = self.entries.get(os.path.normcase(path))
        if not entry or entry[0] != size or entry[1] != mtime:
            return None
        try:
            return _from_json(entry[2])
        except (TypeError, ValueError):
            return None

    def put(self, path: str, size: int, mtime: float, meta: Meta) -> None:
        entry = [size, mtime, _to_json(meta)]
        key = os.path.normcase(path)
        if self.entries.get(key) != entry:
            self.entries[key] = entry
            self.dirty = True

    def save(self) -> None:
        if self.file is None or not self.dirty:
            return
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.file.with_suffix(".tmp")
            tmp.write_text(json.dumps({"version": 1, "photos": self.entries}, separators=(",", ":")), encoding="utf-8")
            os.replace(tmp, self.file)
            self.dirty = False
        except OSError:
            pass
