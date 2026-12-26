"""Folders Media Manager never changes (no Qt; 0.7.133, the user's rule): the Obsidian notes' Images folder holds the
"untouched" cards. Nothing in it is ever written, renamed, moved, sent to the Recycle Bin or tagged, except a colour
label (0.7.149, the user's request). A new copy
(Print size, Edit's copy) is always saved, wherever it goes, under a free name (0.7.140: never an existing file).
Guarded where Photo Manager changes files (fileops, ExifTool's writes, Convert, Crop) and where Media Manager saves
edits (photo_edit.save_edit), so no button can get round it."""
from __future__ import annotations

import os
from collections.abc import Callable

MESSAGE = "This card lives in your Obsidian vault: Media Manager never changes anything there"
folders: Callable[[], list[str]] = lambda: []  # noqa: E731 (set by the shell: card_library's folder)
_installed = False
_made: set[str] = set()  # new copies Media Manager made (their tags may be written, wherever they are)


def made(path: str) -> None:
    """path is a new copy this app just made: not an untouched card."""
    _made.add(os.path.normcase(os.path.abspath(path)))


def protected(path: str) -> bool:
    """path is in (or is) one of the protected folders."""
    if not path:
        return False
    p = os.path.normcase(os.path.abspath(path))
    if p in _made:
        return False
    for folder in folders():
        if folder:
            f = os.path.normcase(os.path.abspath(folder)).rstrip("\\/")
            if p == f or p.startswith(f + os.sep):
                return True
    return False


def check(*paths: str) -> None:
    """Raise OSError if any path is protected."""
    if any(protected(p) for p in paths if p):
        raise PermissionError(MESSAGE)


LABEL = "-XMP-xmp:Label="
CLEARS = {"-P", "-XMP-xmp:Rating=", "-XMP-xmpDM:Good="}  # (Labels' None also clears Star and Bookmark)
labelled: Callable[[str, str], None] = lambda path, label: None  # noqa: E731 (set by card_library: noted)


def label_only(args: list[str]) -> str | None:
    """The colour label these ExifTool args write, if that's all they do (else None). The one change allowed on a card
    (0.7.149, the user's request: "I'd like to be able to use the color labels on things in the Images folder")."""
    labels = [a[len(LABEL):] for a in args if a.startswith(LABEL)]
    if len(labels) != 1 or any(a not in CLEARS and not a.startswith(LABEL) for a in args):
        return None
    return labels[0]


def install() -> None:
    """Wrap every place that changes files (once)."""
    global _installed
    if _installed:
        return
    _installed = True
    from photo_manager.core import exiftool, fileops
    from photo_manager.ui import main_window

    recycle, move, copy, rename, move_one = (fileops.recycle, fileops.move, fileops.copy, fileops.rename,
                                             fileops.move_one)

    def safe_recycle(paths: list[str]) -> list[tuple[str, str]]:
        kept = [(p, MESSAGE) for p in paths if protected(p)]
        return kept + recycle([p for p in paths if not protected(p)])

    def safe_moving(work):  # type: ignore[no-untyped-def]
        def moving(paths: list[str], folder: str):  # type: ignore[no-untyped-def]
            if protected(folder):
                return {}, [(p, MESSAGE) for p in paths]
            if work is copy:
                return work(paths, folder)
            done, failures = work([p for p in paths if not protected(p)], folder)
            return done, failures + [(p, MESSAGE) for p in paths if protected(p)]
        return moving

    def safe_rename(plan: dict[str, str]):  # type: ignore[no-untyped-def]
        bad = {s: d for s, d in plan.items() if protected(s) or protected(d)}
        done, failures = rename({s: d for s, d in plan.items() if s not in bad})
        return done, failures + [(s, MESSAGE) for s in bad]

    def safe_move_one(src: str, dest: str, retry_seconds: float | None = None) -> None:
        check(src, dest)
        move_one(src, dest, retry_seconds)

    fileops.recycle, fileops.rename, fileops.move_one = safe_recycle, safe_rename, safe_move_one
    fileops.move, fileops.copy = safe_moving(move), safe_moving(copy)
    write = exiftool.ExifTool.write

    def safe_write(self, path: str, args: list[str]) -> str | None:  # type: ignore[no-untyped-def]
        if protected(path):
            label = label_only(args)
            if label is None:
                return MESSAGE
            error = write(self, path, args)  # (colour labels are allowed on cards: the user's request, 0.7.149)
            if error is None:
                labelled(path, label)
            return error
        return write(self, path, args)

    exiftool.ExifTool.write = safe_write
    convert_file, save_crop = main_window.convert_file, main_window.save_crop

    def safe_convert(path: str, *args, **kwargs):  # type: ignore[no-untyped-def]
        check(path)  # (its new file would be put beside it)
        return convert_file(path, *args, **kwargs)

    def safe_crop(path: str, *args, **kwargs):  # type: ignore[no-untyped-def]
        check(path)
        return save_crop(path, *args, **kwargs)

    main_window.convert_file, main_window.save_crop = safe_convert, safe_crop
