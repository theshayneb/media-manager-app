"""Photos' Library (the user's approved mock-up, 0.7.98): every photo and video in one folder and all its folders
(OneDrive › Pictures unless chosen: ⚙ › Library folder…), grouped by year, then month. It's shown like a label view
(photo_views: its own sort, grouping and folds) under the key KEY, which moves in the Folders list like any folder.
Files only in OneDrive (not on this PC) aren't read: reading them would download them. Their date comes from their
name, else from the file's modified date, and they get no thumbnail."""

from __future__ import annotations

import os
import re
from datetime import datetime

KEY = "photo-library"
GROUP = "yearmonth"
ONLINE_ONLY = 0x400000 | 0x40000 | 0x1000  # RECALL_ON_DATA_ACCESS, RECALL_ON_OPEN, OFFLINE
_DATE = re.compile(r"(?<!\d)((?:19|20)\d\d)[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)")


def root(media) -> str:  # type: ignore[no-untyped-def]
    """The Library's folder: the one chosen, else OneDrive's Pictures (else Windows' Pictures)."""
    chosen = getattr(media, "photo_library_folder", "") or ""
    if chosen and os.path.isdir(chosen):
        return chosen
    from .faces.scan import pictures_folder

    return pictures_folder() or ""


def view(media) -> dict:  # type: ignore[no-untyped-def]
    """Its settings, kept like a label view's (group, sort, reverse); newest first to start with."""
    kept = getattr(media, "photo_library", None)
    if not isinstance(kept, dict):
        kept = {}
        media.photo_library = kept
    kept.setdefault("group", GROUP)
    kept.setdefault("sort", "date")
    kept.setdefault("reverse", True)
    kept["id"], kept["library"], kept["name"] = "library", True, "Library"
    return kept


def online_only(st: os.stat_result) -> bool:
    return bool(getattr(st, "st_file_attributes", 0) & ONLINE_ONLY)


def listing(folder: str, online: set[str]) -> list:
    """Every photo and video in folder and its folders; online gets the ones only in OneDrive (normcase paths)."""
    from photo_manager.ui.grid import scan_media

    found = scan_media(folder, subfolders=True)
    online.clear()
    online.update(os.path.normcase(p) for p, _k, st in found if online_only(st))
    return found


def date_of(path: str) -> datetime | None:
    """A file we don't read: the date in its name ("PXL_20261218_…"), else its modified date."""
    m = _DATE.search(os.path.basename(path))
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), 12)
        except ValueError:
            pass
    try:
        return datetime.fromtimestamp(os.stat(path).st_mtime)
    except (OSError, ValueError):
        return None


def in_camera_roll(folder: str) -> bool:
    """Camera Roll, or a folder inside it: its subfolders' photos are always shown, whatever the grouping (0.7.152,
    the user's rule)."""
    parts = os.path.normpath(folder or "").replace("\\", "/").split("/")
    return any(p.casefold() == "camera roll" for p in parts)
