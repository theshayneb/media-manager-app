"""Finding, renaming, moving and deleting the books in a Books folder."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from send2trash import send2trash

from music_manager.core.fileops import friendly_error, move_file, same_path, unique_path

from .info import book_info
from .naming import BookInfo, is_book, make_name, read_name, split_ext

SKIP_DIRS = {"@eadir", "#recycle", "$recycle.bin", "system volume information"}


@dataclass
class Book:
    path: str
    size: int
    inside: BookInfo = field(default_factory=BookInfo)  # what the file says about itself

    @property
    def name(self) -> str:
        return os.path.basename(self.path)

    @property
    def folder(self) -> str:
        return os.path.dirname(self.path)

    def info(self, read: list[str]) -> BookInfo:
        """Inside the book first; what's missing there is read from the file name (the user's choice)."""
        return self.inside.filled_from(read_name(self.name, read))

    def new_name(self, pattern: str, read: list[str]) -> str:
        return make_name(pattern, self.info(reading(pattern, read)), split_ext(self.name)[1])


def reading(pattern: str, read: list[str]) -> list[str]:
    """The reading patterns, the new-name pattern first: a book already named by it reads back the same
    ("Dune - Frank Herbert" isn't read as author Dune by "{author} - {title}")."""
    return [pattern] + [r for r in read if r != pattern]


def book_paths(folder: str) -> list[str]:
    """Every EPUB and PDF in folder and its subfolders, by path (the names only: quick)."""
    out: list[str] = []
    if not folder or not os.path.isdir(folder):
        return out
    for root, dirs, files in os.walk(folder, onerror=lambda _e: None):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in SKIP_DIRS]
        out.extend(os.path.join(root, f) for f in files if is_book(f))
    return sorted(out, key=str.casefold)


def list_books(folder: str) -> list[Book]:
    """The books, each with what it says about itself."""
    out = []
    for p in book_paths(folder):
        try:
            size = os.path.getsize(p)
        except OSError:
            continue
        out.append(Book(p, size, book_info(p)))
    return out


def rename_plan(books: list[Book], pattern: str, read: list[str]) -> list[tuple[Book, str | None, str]]:
    """[(book, new path or None, note)], never clashing with another file."""
    out = []
    taken: set[str] = set()
    for b in books:
        new = b.new_name(pattern, read)
        if not new:
            out.append((b, None, "no title found"))
            continue
        if new == b.name:
            out.append((b, None, "already named this way"))
            continue
        target = unique_path(Path(b.folder) / new, taken, ignore=b.path)
        taken.add(os.path.normcase(str(target)))
        out.append((b, str(target), ""))
    return out


def rename(plan: dict[str, str]) -> tuple[dict[str, str], list[tuple[str, str]]]:
    done, failures = {}, []
    for src, dest in plan.items():
        try:
            if os.path.exists(dest) and not same_path(src, dest):
                raise FileExistsError(f"{os.path.basename(dest)} already exists")
            move_file(src, dest)
            done[src] = dest
        except OSError as exc:
            failures.append((src, friendly_error(exc)))
    return done, failures


def move(paths: list[str], folder: str) -> tuple[dict[str, str], list[tuple[str, str]]]:
    done, failures = {}, []
    for p in paths:
        try:
            dest = str(unique_path(Path(folder) / os.path.basename(p)))
            move_file(p, dest)
            done[p] = dest
        except OSError as exc:
            failures.append((p, friendly_error(exc)))
    return done, failures


def recycle(paths: list[str]) -> list[tuple[str, str]]:
    failures = []
    for p in paths:
        try:
            send2trash(p)
        except OSError as exc:
            failures.append((p, friendly_error(exc)))
    return failures
