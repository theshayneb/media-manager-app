"""A copy of the PC's settings in OneDrive (Documents\\Phone\\Media Manager\\PC settings), no Qt. Written when Media
Manager closes; read back at start on a PC that has none of them yet (a new PC, or Windows set up again), so
the keyword sets, folders, rename pattern, Steam import and the rest don't have to be set up again."""

from __future__ import annotations

import shutil
from pathlib import Path

FOLDER = Path("Documents") / "Phone" / "Media Manager" / "PC settings"


def _files() -> list[tuple[Path, str]]:
    """(the file on this PC, its name in the backup)."""
    from music_manager.core import settings as music
    from photo_manager.core import settings as photo

    from . import settings as media

    return [
        (photo.config_dir() / "settings.json", "Photos settings.json"),
        (photo.config_dir() / "steam_imported.txt", "Photos steam_imported.txt"),
        (photo.config_dir() / "video_imported.txt", "Photos video_imported.txt"),
        (music.config_dir() / "settings.json", "Music settings.json"),
        (media.config_dir() / "settings.json", "Media Manager settings.json"),
    ]


def back_up(root: Path | None) -> int:
    """Copy the settings into OneDrive (only those that changed). Returns how many were copied."""
    if root is None:
        return 0
    folder = root / FOLDER
    copied = 0
    for local, name in _files():
        try:
            if not local.exists():
                continue
            target = folder / name
            if target.exists() and target.read_bytes() == local.read_bytes():
                continue
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(local, target)
            copied += 1
        except OSError:
            continue
    return copied


def restore_if_new(root: Path | None) -> int:
    """On a PC with none of the settings yet: copy them back from OneDrive. Returns how many were restored."""
    if root is None:
        return 0
    files = _files()
    if any(local.exists() for local, name in files if name.endswith("settings.json")):
        return 0  # this PC has its own settings: never overwritten
    restored = 0
    for local, name in files:
        backup = root / FOLDER / name
        try:
            if backup.exists():
                local.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(backup, local)
                restored += 1
        except OSError:
            continue
    return restored
