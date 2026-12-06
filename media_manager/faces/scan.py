"""Looking through the photos (no Qt): every photo in a folder (and its folders) that isn't known yet or has
changed: its keywords (ExifTool) and its faces (engine). Photos only in OneDrive (not on this PC) are skipped,
so nothing is downloaded."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from .engine import Engine, online_only
from .store import Store

EXTS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".tif", ".tiff"}


def photos_in(folder: str) -> list[tuple[str, float, int]]:
    """(path, modified, size) of every photo under folder."""
    out = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if os.path.splitext(f)[1].lower() in EXTS:
                p = os.path.join(root, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                out.append((p, st.st_mtime, st.st_size))
    return out


def keywords_of(et, paths: list[str]) -> dict[str, list[str]]:  # type: ignore[no-untyped-def]
    """Each photo's keywords (XMP and IPTC), read in one go."""
    out: dict[str, list[str]] = {}
    if et is None or not paths:
        return out
    for data in et.read(paths, ["-XMP:Subject", "-IPTC:Keywords"]):
        src = os.path.normpath(str(data.get("SourceFile", "")))
        kws: list[str] = []
        for key in ("XMP:Subject", "IPTC:Keywords"):
            v = data.get(key)
            for k in (v if isinstance(v, list) else [v] if v is not None else []):
                k = str(k).strip()
                if k and k.lower() not in {x.lower() for x in kws}:
                    kws.append(k)
        out[src] = kws
    return out


class Scan:
    """One pass over a folder. stop() asks it to finish soon (the app closing)."""

    def __init__(self, store: Store, folder: str, et) -> None:  # type: ignore[no-untyped-def]
        self.store, self.folder, self.et = store, folder, et
        self.stopped = False
        self.online_only = 0

    def stop(self) -> None:
        self.stopped = True

    def run(self, progress: Callable[[int, int], None] = lambda done, total: None, batch: int = 25) -> int:
        """Look at what's new or changed; returns how many photos were looked at."""
        files = photos_in(self.folder)
        known = self.store.known()
        here = {os.path.normpath(p) for p, _m, _s in files}
        self.store.forget([p for p in known if p.startswith(os.path.normpath(self.folder)) and p not in here])
        todo = [(p, m, s) for p, m, s in files if known.get(os.path.normpath(p)) != (m, s)]
        self.online_only = sum(1 for p, _m, _s in todo if online_only(p))
        todo = [t for t in todo if not online_only(t[0])]
        if not todo:
            progress(0, 0)
            return 0
        engine = Engine()
        done = 0
        for start in range(0, len(todo), batch):
            if self.stopped:
                break
            chunk = todo[start:start + batch]
            keywords = keywords_of(self.et, [p for p, _m, _s in chunk])
            for path, mtime, size in chunk:
                if self.stopped:
                    break
                norm = os.path.normpath(path)
                try:
                    faces = engine.faces(path)
                except Exception:  # noqa: BLE001 - a photo that can't be read: no faces
                    faces = []
                self.store.put(norm, mtime, size, keywords.get(norm, []), faces)
                done += 1
                progress(done, len(todo))
        return done


def pictures_folder() -> str | None:
    """OneDrive's Pictures on this PC (the user's choice: all of it), else Windows' Pictures."""
    from ..companion import onedrive_folder

    root = onedrive_folder()
    for p in ([root / "Pictures"] if root else []) + [Path.home() / "Pictures"]:
        if p.is_dir():
            return str(p)
    return None
