"""December Daily's pages (the user's approved mock-up; no Qt). Each day is a spread of two facing pages of the
album's page size (6 × 4 in 2026; set per label view, "page"). The right page is chosen; the left page is the back of
the day before's right page (layouts.Plan.day_left). A 6 × 4 page is one of four page protectors (the user's list):
2 × 3x4, 1 × 6x4, 6 × 2x2 (two rows of three), or 4x4 + 2 × 2x2 (4x4 on the left, the 2x2s stacked on the right).
A page not chosen yet counts as one pocket of the page size.

A day's prints and cards fill its pockets by the size in their names ("… - 3x4 Border.jpg", "3x4 - Joy - …jpg"),
left page first, in name order; so nobody has to say which pocket a card went in. A photo with no size in its name
(the original, "12-01-2026 07-17-50 PM.jpg") goes into a pocket of its shape: tall, wide or square (0.7.67).
"""

from __future__ import annotations

import os
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

from .layouts import Layout, Pocket

DEFAULT_PAGE = "6x4"
PAGE_SIZES = ["6x4", "4x6", "4x4", "6x8", "8x8", "9x12", "12x12"]  # the Album page box + the view's dialog


def short_date(day) -> str:  # type: ignore[no-untyped-def]
    """"Dec 20": a month's three-letter name, June and July whole (the user's request)."""
    month = f"{day:%B}"
    return f"{month if len(month) <= 4 else month[:3]} {day.day}"


def inches(size: str) -> tuple[int, int]:
    a, b = size.split("x")
    return int(a), int(b)


def shown(size: str) -> str:
    """ "6x4" → "6 × 4" """
    w, h = inches(size)
    return f"{w} × {h}"


def shape(w: float, h: float) -> str:
    return "tall" if w < h * 0.92 else "wide" if w > h * 1.08 else "square"


def _page(name: str, page: str, boxes: list[tuple[int, int, int, int]], about: str) -> Layout:
    pw, ph = inches(page)
    pockets = [Pocket(x / pw, y / ph, w / pw, h / ph, shape(w, h), f"{w}x{h}") for x, y, w, h in boxes]
    return Layout(name, "", pockets, built_in=True, about=about)


# The page protectors for each page size (only 6 × 4 so far: tell Claude another size's).
PAGES: dict[str, list[tuple[str, list[tuple[int, int, int, int]], str]]] = {
    "6x4": [
        ("2 × 3x4", [(0, 0, 3, 4), (3, 0, 3, 4)], "2 tall 3x4"),
        ("1 × 6x4", [(0, 0, 6, 4)], "1 wide 6x4"),
        ("6 × 2x2", [(x * 2, y * 2, 2, 2) for y in range(2) for x in range(3)], "6 square 2x2, two rows of three"),
        ("4x4 + 2 × 2x2", [(0, 0, 4, 4), (4, 0, 2, 2), (4, 2, 2, 2)],
         "1 4x4 on the left, 2 2x2 stacked on the right"),
    ],
}


def day_pages(page: str) -> list[Layout]:
    """The page protectors for a page size (else just one pocket the size of the page)."""
    if page in PAGES:
        return [_page(name, page, boxes, about) for name, boxes, about in PAGES[page]]
    return [whole_page(page)]


def whole_page(page: str) -> Layout:
    w, h = inches(page)
    return _page(f"1 × {page}", page, [(0, 0, w, h)], f"1 {shape(w, h)} {page}")


def by_name(page: str, name: str | None) -> Layout | None:
    return next((lay for lay in day_pages(page) if lay.name == name), None) if name else None


_SIZE = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d{1,2})?)\s*[x×]\s*(\d{1,2}(?:\.\d{1,2})?)(?![\d.])", re.IGNORECASE)


_PRINTED = re.compile(r"\s+(?:Border|No)\b", re.IGNORECASE)


def size_in_name(path: str) -> str | None:
    """The print size in a file's name: "12-06-2026 - 3x4 Border.jpg" → "3x4"; None when there's none.
    A print copy made from another one ("… - 3x4 Border - 4x4 Border.jpg") is the LAST "<size> Border/No" (Print
    size adds its own at the end; Bug 40); else the first size (a card: "3x4 - Joy - 12-06-2026.jpg")."""
    name = os.path.basename(path)
    found = list(_SIZE.finditer(name))
    printed = [m for m in found if _PRINTED.match(name, m.end())]
    m = (printed or found or [None])[-1 if printed else 0]
    return f"{float(m.group(1)):g}x{float(m.group(2)):g}" if m else None


@dataclass
class DayFill:
    """A day's pockets: (side, size, the print or card in it or None), left page first."""
    pockets: list[tuple[str, str, str | None]] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)  # prints that fit no pocket left (or have no size in their name)

    @property
    def total(self) -> int:
        return len(self.pockets)

    @property
    def filled(self) -> int:
        return sum(1 for _s, _z, path in self.pockets if path)

    @property
    def state(self) -> str:
        """ "full" | "started" | "empty" """
        if self.total and self.filled == self.total:
            return "full"
        return "started" if self.filled or self.extra else "empty"

    def planned(self) -> str:
        return describe(Counter(size for _s, size, path in self.pockets if path))

    def missing(self) -> str:
        return describe(Counter(size for _s, size, path in self.pockets if not path))

    def empty_sizes(self) -> set[str]:
        return {size for _s, size, path in self.pockets if not path}


def describe(counts: Counter) -> str:
    def order(size: str) -> tuple[int, int]:
        w, h = inches(size)
        return (w * h, w)

    return " · ".join(f"{counts[s]} {s}" for s in sorted(counts, key=order) if counts[s])


def fill_day(left: Layout | None, right: Layout | None, page: str, paths: list[str],
             shape_of: Callable[[str], str | None] | None = None) -> DayFill:
    """Put the day's prints into the spread's pockets by size (a page not chosen: one pocket the page's size).
    shape_of(path): a photo's shape ("tall"/"wide"/"square"), for those with no size in their names."""
    fill = DayFill()
    for side, layout in (("Left", left), ("Right", right)):
        for pocket in (layout or whole_page(page)).pockets:
            fill.pockets.append((side, pocket.size, None))
    ordered = sorted(paths, key=lambda p: os.path.basename(p).casefold())
    sized = [p for p in ordered if size_in_name(p)]
    for path in sized + [p for p in ordered if not size_in_name(p)]:  # (prints first: their size is certain)
        size = size_in_name(path)
        if size:
            spot = next((n for n, (_s, z, p) in enumerate(fill.pockets) if p is None and z == size), None)
        else:
            form = shape_of(path) if shape_of is not None else None
            spot = next((n for n, (_s, z, p) in enumerate(fill.pockets)
                         if p is None and form and shape(*inches(z)) == form), None)
        if spot is None:
            fill.extra.append(path)
        else:
            side, z, _p = fill.pockets[spot]
            fill.pockets[spot] = (side, z, path)
    return fill
