"""Match a week (0.7.157, the user's request and approved mock-up): what a scrapbook week is about (Card library's
themes, by simple rules from the daily notes) and its colours (from the week's photos), so the Card library can show
the cards that go with it. No Qt; only reads; nothing leaves the PC. Run it in the background."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from PIL import Image

from . import card_notes, story
from .obsidian import _online_only

PLACES = "Planning & Productivity/Travel & Places"  # in the vault: a place's note, with its tags
MEDIA = "Media"                                     # in the vault: a folder per kind (Movies, Video Games…)
# By date, strongest: (first month, day, last month, day, theme). The user's: christmas is December 15–26.
BY_DATE = ((12, 15, 12, 26, "christmas"), (12, 31, 12, 31, "new year"), (1, 1, 1, 1, "new year"),
           (10, 1, 10, 31, "halloween"))
# By what was done: theme → how much one day of it counts (games and shows are in nearly every week, so less).
BY_DAY = {"friends & family": 3.0, "travel & exploration": 4.0, "books & comics": 2.0, "movies / tv / theatre": 0.7,
          "games & fun": 0.7, "food & drink": 2.0}
ACTIVITIES = {"friends": "friends & family", "travel": "travel & exploration", "reading": "books & comics"}
KINDS = {"books": "books & comics", "movies": "movies / tv / theatre", "tv shows": "movies / tv / theatre",
         "documentaries": "movies / tv / theatre", "video games": "games & fun", "board games": "games & fun"}
PLACE_TAGS = {"dessert": "food & drink", "pizza": "food & drink", "tea": "food & drink"}
SEASONS = ("winter", "winter", "spring", "spring", "spring", "summer", "summer", "summer", "fall", "fall", "fall",
           "winter")
USED_THEMES, USED_COLORS = 2, 4  # so many start highlighted
COLOURS = ("white", "pink", "red", "brown", "orange", "yellow", "green", "teal", "blue", "purple", "grey", "black")
# In photos, walls, wood, skin and shadows are everywhere: those colours count less than a real colour.
WEIGHT = {"brown": 0.4, "black": 0.4, "grey": 0.4, "white": 0.7}
STRONG, SEEN = 0.08, 0.04  # a colour's weighted share: highlighted / shown
EDGE = 0.06                # left out all round (a print copy's white border)
MOST_PHOTOS = 40           # looked at for the colours, spread over the week
SMALL = 176


@dataclass
class Found:
    """A week's themes and colours, strongest first; pictures = (path, small picture) for the row."""
    themes: list[str] = field(default_factory=list)
    colors: list[str] = field(default_factory=list)
    strong: int = 0  # how many of colors are strong enough to start highlighted
    pictures: list = field(default_factory=list)


# ------------------------------------------------------------------ themes
def _targets(values: list[str]) -> list[str]:
    out = []
    for v in values:
        m = story._LINK.search(v)
        out.append(re.sub(r"\.md$", "", (m.group(1) if m else v).replace("\\", "/").strip(), flags=re.IGNORECASE))
    return out


def media_kinds(vault: Path) -> dict[str, str]:
    """Every media note's name (lower case) → its folder in Media (lower case). Names only: no note is opened."""
    kinds: dict[str, str] = {}
    try:
        folders = [e for e in os.scandir(vault / MEDIA) if e.is_dir()]
    except OSError:
        return kinds
    for folder in folders:
        for _root, _dirs, files in os.walk(folder.path):
            for name in files:
                if name.lower().endswith(".md"):
                    kinds.setdefault(name[:-3].lower(), folder.name.lower())
    return kinds


def _place_themes(vault: Path, target: str) -> set[str]:
    note = vault / PLACES / (target.rsplit("/", 1)[-1] + ".md")
    try:
        if _online_only(note.stat()):
            return set()
        tags = story.properties(note.read_text(encoding="utf-8-sig", errors="replace")).get("tags", [])
    except OSError:
        return set()
    return {PLACE_TAGS[t] for v in tags for t in re.split(r"[\s,#]+", v.lower()) if t in PLACE_TAGS}


def themes(vault: Path | None, start: date, last: date) -> list[str]:
    """The week's themes, strongest first: by date, then by what was done, else the season."""
    days = [start + timedelta(days=n) for n in range((last - start).days + 1)]
    dated = [theme for m1, d1, m2, d2, theme in BY_DATE if any((m1, d1) <= (d.month, d.day) <= (m2, d2) for d in days)]
    score: dict[str, float] = {}
    if vault is not None:
        kinds = media_kinds(vault)
        for day in days:
            note = vault / story.FOLDER / f"{day:%Y}" / f"{day:%Y-%m-%d}.md"
            try:
                if _online_only(note.stat()):
                    continue
                p = story.properties(note.read_text(encoding="utf-8-sig", errors="replace"))
            except OSError:
                continue
            found = {ACTIVITIES.get(re.sub(r"^[^\w]+", "", a).strip().casefold(), "") for a in p.get("activities", [])}
            for target in _targets(p.get("related", [])):
                parts = target.lower().split("/")
                kind = parts[1] if len(parts) > 2 and parts[0] == MEDIA.lower() else kinds.get(parts[-1], "")
                found.add(KINDS.get(kind, ""))
            for target in _targets(p.get("places", [])):
                found |= _place_themes(vault, target)
            for theme in found - {""}:
                score[theme] = score.get(theme, 0) + BY_DAY[theme]
    order = list(BY_DAY)
    done = sorted(score, key=lambda t: (-score[t], order.index(t)))
    return list(dict.fromkeys(dated + done)) or [SEASONS[days[len(days) // 2].month - 1]]


# ------------------------------------------------------------------ colours
def shares(im: Image.Image) -> dict[str, float]:
    """How much of a picture is each of the user's colour names (checked against the colours in her card notes)."""
    im = im.convert("RGBA")
    w, h = im.size
    im = im.crop((int(w * EDGE), int(h * EDGE), max(1, int(w * (1 - EDGE))), max(1, int(h * (1 - EDGE)))))
    im.thumbnail((96, 96))
    a = np.asarray(im).reshape(-1, 4)
    a = a[a[:, 3] > 200][:, :3]
    if not len(a):
        return {}
    hsv = np.asarray(Image.fromarray(a.reshape(1, -1, 3).copy()).convert("HSV")).reshape(-1, 3).astype(float)
    hue, s, v = hsv[:, 0] * 360 / 255, hsv[:, 1] / 255, hsv[:, 2] / 255
    named = np.full(len(hue), -1)

    def put(mask, name: str) -> None:  # type: ignore[no-untyped-def]
        named[(named < 0) & mask] = COLOURS.index(name)

    put((v < 0.22) | ((s < 0.25) & (v < 0.36)), "black")
    put(((s < 0.10) & (v > 0.84)) | ((s < 0.18) & (v > 0.9) & (hue > 20) & (hue < 75)), "white")
    put((s < 0.12) | ((s < 0.16) & (v < 0.55)), "grey")
    reds = (hue < 14) | (hue >= 343)
    put(reds & (s < 0.55) & (v > 0.72), "pink")
    put(reds & (v < 0.38), "brown")
    put(reds, "red")
    put((hue >= 318) | ((hue >= 300) & (s > 0.45)), "pink")
    put((hue < 37) & (s > 0.5) & (v > 0.78), "orange")
    put(hue < 37, "brown")
    put((hue < 56) & (v > 0.72) & (s > 0.3), "yellow")
    put((hue < 48) | ((hue < 56) & (s < 0.25)), "brown")
    put(hue < 158, "green")
    put(hue < 193, "teal")
    put(hue < 246, "blue")
    put(hue < 361, "purple")
    counts = np.bincount(named, minlength=len(COLOURS)) / len(named)
    return {name: float(n) for name, n in zip(COLOURS, counts, strict=True) if n > 0}


def colours(each: list[dict[str, float]]) -> tuple[list[str], int]:
    """The week's colours, strongest first, and how many of them start highlighted."""
    each = [e for e in each if e]
    if not each:
        return [], 0
    score = {c: sum(e.get(c, 0) for e in each) / len(each) * WEIGHT.get(c, 1.5) for c in COLOURS}
    seen = sorted((c for c in COLOURS if score[c] >= SEEN), key=lambda c: -score[c])
    strong = sum(1 for c in seen if score[c] >= STRONG)
    return seen, min(USED_COLORS, max(strong, 1 if seen else 0))


# ------------------------------------------------------------------ the week's photos
def taken_between(entries: list[tuple[str, list]], root: str, start: date, last: date) -> list[str]:
    """Photos under root taken in the week, by date, from what Photos already knows (its meta cache's entries)."""
    from photo_manager.core.media import kind

    inside = os.path.normcase(os.path.normpath(root)) + os.sep
    first, end = start.isoformat(), last.isoformat()
    found = []
    for path, entry in entries:
        if not path.startswith(inside):
            continue
        try:
            taken = entry[2]["date_taken"]["$dt"]
        except (KeyError, IndexError, TypeError):
            continue
        if first <= taken[:10] <= end and kind(path) == "image":
            found.append((taken[:19], path))
    return [p for _t, p in sorted(found)]


def spread(values: list, most: int) -> list:
    """At most so many of them, evenly over the whole list."""
    if len(values) <= most:
        return list(values)
    return [values[i * len(values) // most] for i in range(most)]


def on_this_pc(path: str) -> bool:
    try:
        return not _online_only(os.stat(path))
    except OSError:
        return False


def look(vault: Path | None, start: date, last: date, photos: list[str], cache: Path | None = None) -> Found:
    from photo_manager.core import thumbs

    found = Found(themes(vault, start, last))
    each = []
    for path in spread([p for p in photos if on_this_pc(p)], MOST_PHOTOS):
        im = thumbs.thumbnail(path, SMALL, cache)
        if im is not None:
            found.pictures.append((path, im))
            each.append(shares(im))
    found.colors, found.strong = colours(each)
    return found


# ------------------------------------------------------------------ the cards
def passes(card: card_notes.Card, chosen: dict[str, set[str]]) -> bool:
    """A card for the week: one of the themes AND one of the colours. A stamp by theme only (it has no colour); papers
    aren't matched (the user's rule), unless Type asks for them."""
    types = card_notes.card_pieces(card, "type")
    if types == {"paper"} and not chosen.get("type"):
        return False
    if "stamp" in types:
        chosen = {k: v for k, v in chosen.items() if k != "colors"}
    return card_notes.passes(card, chosen)


def closeness(card: card_notes.Card, wanted: dict[str, list[set[str]]]) -> tuple[int, int]:
    """Best match first: more of the themes, then more of the colours. wanted: each chosen chip's pieces."""
    def n(key: str) -> int:
        have = card_notes.card_pieces(card, key)
        return sum(1 for chip in wanted.get(key, []) if have & chip)

    return -n("themes"), -n("colors")
