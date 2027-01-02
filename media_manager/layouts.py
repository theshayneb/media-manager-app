"""Scrapbook page layouts (Project Life / pocket pages): pictures of pockets, read from the user's Digital
Templates folder (and the three the user sent, built in). The Layouts panel (a tab with Photos' Details)
shows each with its tall and wide pockets, and whether the week's print copies (the Print size copies in the
Project Life folder, by date taken) fill it.

Not done yet, on purpose (the user's "remember, don't implement now"): dragging photos into the pockets,
and clicking a pocket to start Print size with that pocket's size.
"""

from __future__ import annotations

import os
import re
import struct
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

BUILT_IN = Path(__file__).resolve().parent / "assets" / "layouts"
PICTURES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".psd"}
SCAN = 240  # the picture is looked at this many pixels wide (plenty for boxes)


@dataclass
class Pocket:
    x: float  # fractions of the page
    y: float
    w: float
    h: float
    shape: str  # "tall" | "wide" | "square"
    size: str = ""  # a December Daily page's pocket: "3x4", "2x2"… (day_plan)


@dataclass
class Layout:
    name: str
    path: str
    pockets: list[Pocket]
    built_in: bool = False
    about: str = ""  # a December Daily page's description (day_plan)

    def count(self, shape: str) -> int:
        return sum(p.shape == shape for p in self.pockets)

    @property
    def signature(self) -> tuple:
        return tuple(sorted((round(p.x, 1), round(p.y, 1), round(p.w, 1), round(p.h, 1)) for p in self.pockets))

    def summary(self) -> str:
        parts = []
        for shape in ("tall", "wide", "square"):
            n = self.count(shape)
            if n:
                parts.append(f"{n} {shape}")
        return " · ".join(parts) or "no pockets found"


def find_pockets(image: Image.Image) -> list[Pocket]:
    """The boxes of a layout picture: the white areas the grey lines divide it into (the writing inside a box
    doesn't split it). A thin margin round the outside isn't a box."""
    grey = ImageOps.grayscale(image.convert("RGB"))
    page_w, page_h = grey.size
    grey = grey.filter(ImageFilter.MinFilter(5))  # thicken the thin lines so they survive shrinking
    scale = SCAN / page_w
    small = grey.resize((SCAN, max(1, round(page_h * scale))), Image.Resampling.BOX)
    w, h = small.size
    px = small.load()
    white = [[px[x, y] >= 235 for x in range(w)] for y in range(h)]
    seen = [[False] * w for _ in range(h)]
    pockets: list[Pocket] = []
    for sy in range(h):
        for sx in range(w):
            if not white[sy][sx] or seen[sy][sx]:
                continue
            seen[sy][sx] = True
            queue, area = deque([(sx, sy)]), 0
            x0, y0, x1, y1 = sx, sy, sx, sy
            while queue:
                x, y = queue.popleft()
                area += 1
                x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x), max(y1, y)
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h and white[ny][nx] and not seen[ny][nx]:
                        seen[ny][nx] = True
                        queue.append((nx, ny))
            bw, bh = x1 - x0 + 1, y1 - y0 + 1
            if area < 0.02 * w * h or area < 0.6 * bw * bh:  # specks, and the margin round the outside
                continue
            ratio = (bw / bh) * (page_h / h) / (page_w / w) if h and w else 1
            shape = "tall" if ratio < 0.92 else "wide" if ratio > 1.08 else "square"
            pockets.append(Pocket(x0 / w, y0 / h, bw / w, bh / h, shape))
    pockets.sort(key=lambda p: (round(p.y, 1), p.x))
    return pockets


# ------------------------------------------------------------------ PSD templates
def psd_layers(path: str) -> tuple[int, int, list[tuple[str, int, int, int, int, bool]]]:
    """(width, height, [(name, left, top, right, bottom, is_text)]) of a Photoshop file's layers, read straight
    from the file (no Photoshop library needed). Only the layer list is read (a few KB near the start), not the
    pictures (MBs): a template in OneDrive that's online-only isn't downloaded just for this."""
    with open(path, "rb") as f:
        def read(n: int) -> bytes:
            data = f.read(n)
            if len(data) < n:
                raise ValueError("A damaged PSD")
            return data

        head = read(26)
        if head[:4] != b"8BPS":
            raise ValueError("Not a PSD")
        psb = struct.unpack_from(">H", head, 4)[0] == 2
        height, width = struct.unpack_from(">II", head, 14)
        for _ in range(2):  # colour mode data, image resources
            f.seek(struct.unpack(">I", read(4))[0], 1)
        size = ">Q" if psb else ">I"
        step = 8 if psb else 4
        if struct.unpack(size, read(step))[0] == 0:  # no layer and mask info
            return width, height, []
        if struct.unpack(size, read(step))[0] == 0:  # no layer info
            return width, height, []
        count = abs(struct.unpack(">h", read(2))[0])
        layers = []
        for _ in range(count):
            fixed = read(18)
            top, left, bottom, right = struct.unpack_from(">iiii", fixed)
            channels = struct.unpack_from(">H", fixed, 16)[0]
            f.seek(channels * (10 if psb else 6) + 12, 1)  # channel info, blend mode, opacity, flags…
            extra = read(struct.unpack(">I", read(4))[0])
            e = 0
            e += 4 + struct.unpack_from(">I", extra, e)[0]  # layer mask
            e += 4 + struct.unpack_from(">I", extra, e)[0]  # blending ranges
            n = extra[e]
            name = extra[e + 1:e + 1 + n].decode("latin-1")
            e += (1 + n + 3) // 4 * 4
            text = False
            while e + 12 <= len(extra):  # additional layer information
                key = extra[e + 4:e + 8]
                length = struct.unpack_from(">I", extra, e + 8)[0]
                if key == b"luni":  # the full (Unicode) name
                    chars = struct.unpack_from(">I", extra, e + 12)[0]
                    name = extra[e + 16:e + 16 + chars * 2].decode("utf-16-be", "replace").rstrip("\x00")
                elif key in (b"TySh", b"tySh"):
                    text = True
                e += 12 + length + (length % 2)
            layers.append((name, left, top, right, bottom, text))
    return width, height, layers


# A layer is a photo spot when its name has one of these (0.7.161, the user's request: her templates' photo layers
# are named "clipping mask", and she won't rename them all).
SPOT_WORDS = ("photo", "clipping mas")


def spot_name(name: str) -> bool:
    low = name.casefold()
    return any(word in low for word in SPOT_WORDS)


_SPOTS: dict[tuple[str, float, int], list[Pocket]] = {}  # (path, modified, size): read once per version


def psd_spots(path: str) -> list[Pocket]:
    """The photo spots of a PSD template: its layers named with "photo" ("photo", "clip photo", "1-PHOTO",
    "PHOTO HERE"…) or "clipping mask" (SPOT_WORDS), not text layers, not tiny."""
    width, height, layers = psd_layers(path)
    spots = []
    for name, left, top, right, bottom, text in layers:
        w, h = right - left, bottom - top
        if text or not spot_name(name) or w * h < 0.005 * width * height:
            continue
        ratio = w / h if h else 1
        shape = "tall" if ratio < 0.92 else "wide" if ratio > 1.08 else "square"
        spots.append(Pocket(left / width, top / height, w / width, h / height, shape))
    spots.sort(key=lambda p: (round(p.y, 1), p.x))
    return spots


def template_image(path: str, size: int) -> Image.Image | None:
    """A thumbnail of a template: a PSD's flattened picture (as Photoshop saved it), or the picture itself."""
    from io import BytesIO

    try:
        # Read in one go, so the file isn't held open (you may be renaming it in Explorer meanwhile).
        data = Path(path).read_bytes()
        with Image.open(BytesIO(data)) as im:  # (a PSD's frames are its layers: no seek, its picture is first)
            im.thumbnail((size, size), Image.Resampling.LANCZOS)
            return im.convert("RGB")
    except Exception:  # noqa: BLE001
        return None


# ------------------------------------------------------------------ Layouts or Photo Templates
# Layouts are the album's page protectors: the user's hand-drawn JPGs whose names start with "PL". Everything
# else in Digital Templates is a Photo Template (a card or page that goes inside a pocket), grouped by the size
# its name starts with ("3x4 - …"), else "Other".
GROUP_ORDER = ["3x4", "6x4", "3x8", "4x4", "6x8", "6x12"]
OTHER = "Other"


def is_layout(path: Path) -> bool:
    return path.stem.strip().upper().startswith("PL") and path.suffix.lower() in (".jpg", ".jpeg")


def size_group(name: str) -> str:
    m = re.match(r"\s*(\d+)\s*[x×]\s*(\d+)", name, re.IGNORECASE)
    return f"{m.group(1)}x{m.group(2)}" if m else OTHER


def group_sort_key(group: str) -> tuple:
    if group in GROUP_ORDER:
        return (0, GROUP_ORDER.index(group))
    return (2, "") if group == OTHER else (1, group)


@dataclass
class Template:
    name: str
    path: str
    group: str
    spots: list[Pocket] | None  # a PSD's photo spots (None: not a PSD)

    def summary(self) -> str:
        if self.spots is None:
            return Path(self.path).suffix.lstrip(".").upper()
        n = len(self.spots)
        if not n:
            return "no photo spots found"
        if n == 1:
            return f"1 photo spot: {self.spots[0].shape}"
        shapes = [f"{sum(s.shape == shape for s in self.spots)} {shape}" for shape in SHAPES
                  if any(s.shape == shape for s in self.spots)]
        return f"{n} photo spots: " + ", ".join(shapes)


_CARD_DATE = re.compile(r" - (\d{2})-(\d{2})-(\d{4})(?: \(\d+\))?$")


def card_of(file_name: str, groups: dict[str, list[Template]]) -> tuple[str, date] | None:
    """A card filled from a template (template_fill.card_name: "<template> - MM-DD-YYYY.jpg"): (the template's name
    without its size, its date); None for any other file."""
    stem = Path(file_name).stem
    m = _CARD_DATE.search(stem)
    if not m:
        return None
    name = stem[:m.start()]

    def bare(n: str) -> str:  # (a card's size may be another Print size than its template's)
        return re.sub(r"^\s*\d+\s*[x×]\s*\d+\s*-\s*", "", n, flags=re.IGNORECASE)

    if not any(bare(t.name) == bare(name) for ts in groups.values() for t in ts):
        return None
    try:
        day = date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
    except ValueError:
        return None
    return re.sub(r"^\s*\d+\s*[x×]\s*\d+\s*-\s*", "", name, flags=re.IGNORECASE), day


def template_files(folder: str) -> list[Path]:
    """Every picture in folder and its subfolders (not hidden ones)."""
    out: list[Path] = []
    if not folder or not os.path.isdir(folder):
        return out
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith((".", "$", "@", "#")))
        out.extend(Path(root) / f for f in files if Path(f).suffix.lower() in PICTURES)
    return sorted(out, key=lambda p: p.name.casefold())


def load_templates(folder: str) -> dict[str, list[Template]]:
    """The Photo Templates (everything that isn't a Layout), by size group, in the groups' order. A picture with a
    PSD of the same name anywhere in the folder (designers send both, often in "PNG" and "PSD" folders) is left out:
    the PSD is the one that can be filled."""
    groups: dict[str, list[Template]] = {}
    entries = template_files(folder)
    psds = {e.stem.casefold() for e in entries if e.suffix.lower() == ".psd"}
    for entry in entries:
        if is_layout(entry):
            continue
        if entry.suffix.lower() != ".psd" and entry.stem.casefold() in psds:
            continue
        group = size_group(entry.stem)
        spots = None
        if entry.suffix.lower() == ".psd":
            try:
                st = entry.stat()
                key = (str(entry), st.st_mtime, st.st_size)
                if key not in _SPOTS:
                    _SPOTS[key] = psd_spots(str(entry))
                spots = _SPOTS[key]
            except Exception:  # noqa: BLE001
                spots = []
        groups.setdefault(group, []).append(Template(entry.stem, str(entry), group, spots))
    return dict(sorted(groups.items(), key=lambda kv: group_sort_key(kv[0])))


def read_layout(path: Path, built_in: bool = False) -> Layout | None:
    """A Layout's pockets: the boxes of a hand-drawn page-protector picture (a PSD's photo spots, if one is
    given)."""
    try:
        if path.suffix.lower() == ".psd":
            pockets = psd_spots(str(path))
        else:
            with Image.open(path) as im:
                im.seek(0)
                pockets = find_pockets(im)
    except Exception:  # noqa: BLE001  (not a picture we can read)
        return None
    return Layout(path.stem, str(path), pockets, built_in) if pockets else None


def load_layouts(folder: str) -> list[Layout]:
    """The Layouts tab: the folder's page-protector layouts ("PL …" JPGs), then the built-in ones unlike any."""
    found: list[Layout] = []
    for entry in template_files(folder):
        if is_layout(entry):
            layout = read_layout(entry)
            if layout:
                found.append(layout)
    have = {layout.signature for layout in found}
    for entry in sorted(BUILT_IN.glob("*.jpg")):
        layout = read_layout(entry, built_in=True)
        if layout and layout.signature not in have:
            found.append(layout)
    return found


# ------------------------------------------------------------------ the week's print copies
def week_of(day: date, week_start: str) -> date:
    """The first day of day's week (as Photos' week groups)."""
    offset = (day.weekday() + 1) % 7 if week_start == "sunday" else day.weekday()
    return day - timedelta(days=offset)


def date_taken(path: str) -> datetime | None:
    try:
        with Image.open(path) as im:
            exif = im.getexif()
            text = exif.get_ifd(0x8769).get(0x9003) or exif.get(0x0132)
    except Exception:  # noqa: BLE001
        return None
    try:
        return datetime.strptime(str(text).strip()[:19], "%Y:%m:%d %H:%M:%S")
    except (TypeError, ValueError):
        return None


@dataclass
class Week:
    start: date | None  # None: a group of the Photos grid (title), not a week
    tall: int = 0
    wide: int = 0
    square: int = 0
    undated: int = 0
    names: tuple[str, ...] = ()
    title: str = ""
    paths: tuple[str, ...] = ()  # the counted pictures, in date order (the Layouts panel's thumbnails)
    shapes: tuple[str, ...] = ()  # each one's shape ("tall"/"wide"/"square"), as paths


def is_inside(folder: str, parent: str) -> bool:
    """folder is parent or one of its subfolders."""
    if not folder or not parent:
        return False
    f, p = (os.path.normcase(os.path.normpath(x)) for x in (folder, parent))
    return f == p or f.startswith(p.rstrip("\\/") + os.sep)


def shape_of(path: str) -> str | None:
    from photo_manager.core.crop import upright_size

    try:
        w, h = upright_size(path)
    except Exception:  # noqa: BLE001
        return None
    return "tall" if w < h * 0.92 else "wide" if w > h * 1.08 else "square"


def group_prints(paths: list[str], title: str) -> Week:
    """A group of the Photos grid (a week, a subfolder, "No date taken"…): dated or not, every picture counts."""
    from .print_sheet import is_sheet

    paths = [p for p in paths if not is_sheet(p)]  # (a saved Print sheet isn't a print copy)
    week = Week(None, title=title)
    shapes = []
    for path in paths:
        shape = shape_of(path)
        if shape:
            setattr(week, shape, getattr(week, shape) + 1)
        shapes.append(shape or "")
    week.names = tuple(sorted(os.path.basename(p) for p in paths))
    week.paths = tuple(paths)  # (the grid's order)
    week.shapes = tuple(shapes)
    return week


def week_prints(folder: str, start: date, last: date | None = None,
                skip: Callable[[str], bool] | None = None) -> Week:
    """The print copies in folder taken from start to last (a scrapbook week): how many tall, wide, square.
    skip(path): left out (a labelled photo: it's for its label's album, not regular Project Life)."""
    week = Week(start)
    if not folder or not os.path.isdir(folder):
        return week
    end, names, found = (last or start + timedelta(days=6)) + timedelta(days=1), [], []
    for entry in Path(folder).iterdir():
        if not entry.is_file() or entry.suffix.lower() not in PICTURES:
            continue
        from .print_sheet import is_sheet

        if is_sheet(str(entry)):  # a saved Print sheet isn't a print copy
            continue
        if skip is not None and skip(str(entry)):
            continue
        taken = date_taken(str(entry))
        if taken is None:
            week.undated += 1
            continue
        if not start <= taken.date() < end:
            continue
        shape = shape_of(str(entry))
        if shape is None:
            continue
        setattr(week, shape, getattr(week, shape) + 1)
        names.append(entry.name)
        found.append((taken, entry.name.lower(), str(entry), shape))
    week.names = tuple(sorted(names))
    week.paths = tuple(p for _t, _n, p, _s in sorted(found))
    week.shapes = tuple(s for _t, _n, _p, s in sorted(found))
    return week


SHAPES = ("tall", "wide", "square")


def needs(pages: list[Layout]) -> dict[str, int]:
    """How many tall, wide and square pockets the pages have together."""
    return {shape: sum(page.count(shape) for page in pages) for shape in SHAPES}


def describe(need: dict[str, int]) -> str:
    return ", ".join(f"{n} {shape}" for shape, n in need.items() if n) or "nothing"


def planned_missing(pages: list[Layout], week: Week) -> tuple[str, str]:
    """The Layouts panel's line (the user's approved mock-up): what the week has ("2 tall, 1 wide") and what the
    spread still needs ("" when nothing)."""
    need = needs(pages)
    have = {shape: getattr(week, shape) for shape in SHAPES}
    missing = {shape: need[shape] - have[shape] for shape in SHAPES if need[shape] > have[shape]}
    return describe(have), (describe(missing) if missing else "")


def assign(pages: list[Layout | None], week: Week, placed: dict | None = None) -> list[list[str | None]]:
    """The week's prints put into the spread's pockets by shape, in date order (how the Layouts tab draws the
    spread: a pocket with a print, or empty). One list per page, a path or None per pocket.
    placed = where you dragged them (0.7.93): "<page>:<pocket>" → the print's file name; one that's still this
    week's and the pocket's shape goes there first, the rest fill in by date."""
    shapes = dict(zip(week.paths, week.shapes or ("",) * len(week.paths), strict=False))
    by_name = {os.path.basename(p): p for p in week.paths}
    out: list[list[str | None]] = [[None] * len(page.pockets) if page else [] for page in pages]
    used: set[str] = set()
    for key, name in (placed or {}).items():
        try:
            page_i, pocket_i = (int(x) for x in str(key).split(":"))
            page = pages[page_i]
            pocket = page.pockets[pocket_i] if page else None
        except (ValueError, IndexError):
            continue
        path = by_name.get(name) if isinstance(name, str) else None
        if pocket is None or path is None or path in used or shapes.get(path) != pocket.shape:
            continue
        out[page_i][pocket_i] = path
        used.add(path)
    left = [(p, shapes[p]) for p in week.paths if p not in used]
    for page_i, page in enumerate(pages):
        for pocket_i, pocket in enumerate(page.pockets if page else []):
            if out[page_i][pocket_i] is not None:
                continue
            found = next((i for i, (_p, s) in enumerate(left) if s == pocket.shape), None)
            out[page_i][pocket_i] = left.pop(found)[0] if found is not None else None
    return out


def placed_of(filled: list[list[str | None]]) -> dict[str, str]:
    """A spread's pockets as Plan keeps them ("<page>:<pocket>" → file name)."""
    return {f"{pi}:{ki}": os.path.basename(path) for pi, row in enumerate(filled)
            for ki, path in enumerate(row) if path}


def fit(layout: Layout | list[Layout], week: Week) -> tuple[bool, str]:
    """(fits, what to say): the week's pictures against the pockets of a layout (or a spread of them)."""
    pages = layout if isinstance(layout, list) else [layout]
    need = needs(pages)
    short = [f"{need[s] - getattr(week, s)} more {s}" for s in SHAPES if need[s] > getattr(week, s)]
    if short:
        return False, "needs " + ", ".join(short)
    spare = (week.tall + week.wide + week.square) - sum(need.values())
    return True, "✓ fits" + (" this week" if week.start else "") + (f" ({spare} left over)" if spare else "")


# ------------------------------------------------------------------ the page plan
PLAN_FILE = "Layout plan.json"


class Plan:
    """Which layout is on which page, saved in the Project Life folder ("Layout plan.json").

    Each week is a spread. You choose its right page; the back of that sheet (the same layout, mirrored) is the
    next week's left page, so that one is fixed ("locked"). Week 1 starts the year's album: both its pages are
    yours to choose (as is a left page whose previous week has no right page yet)."""

    def __init__(self, folder: str):
        self.path = Path(folder) / PLAN_FILE if folder else None
        self.weeks: dict[str, dict[str, str]] = {}
        self.days: dict[str, dict[str, str]] = {}  # December Daily: "2026-12-06" → {"right": "2 × 3x4"}
        try:
            import json

            data = json.loads(self.path.read_text(encoding="utf-8")) if self.path else {}
            self.weeks = {k: dict(v) for k, v in data.get("weeks", {}).items() if isinstance(v, dict)}
            self.days = {k: dict(v) for k, v in data.get("days", {}).items() if isinstance(v, dict)}
        except (OSError, ValueError, AttributeError):
            self.weeks, self.days = {}, {}

    @staticmethod
    def key(year: int, number: int) -> str:
        return f"{year}-{number:02d}"

    # December Daily (day_plan): each day is a spread too; its left page is the back of the day before's right page.
    def day_right(self, day: date) -> str | None:
        return self.days.get(day.isoformat(), {}).get("right")

    def day_left(self, day: date) -> tuple[str | None, bool]:
        if day.day > 1:
            back = self.day_right(day - timedelta(days=1))
            if back:
                return back, True
        return self.days.get(day.isoformat(), {}).get("left"), False

    def choose_day(self, day: date, side: str, name: str | None) -> None:
        entry = self.days.setdefault(day.isoformat(), {})
        if name:
            entry[side] = name
        else:
            entry.pop(side, None)
        if not entry:
            self.days.pop(day.isoformat(), None)
        self.save()

    def right(self, year: int, number: int) -> str | None:
        return self.weeks.get(self.key(year, number), {}).get("right")

    def left(self, year: int, number: int) -> tuple[str | None, bool]:
        """(layout name, locked): the back of last week's right page, else the one chosen for this week."""
        if number > 1:
            back = self.right(year, number - 1)
            if back:
                return back, True
        return self.weeks.get(self.key(year, number), {}).get("left"), False

    def placed(self, year: int, number: int) -> dict[str, str]:
        """Where the week's prints were dragged in its spread (0.7.93): "<page>:<pocket>" → file name."""
        found = self.weeks.get(self.key(year, number), {}).get("placed")
        return dict(found) if isinstance(found, dict) else {}

    def place(self, year: int, number: int, placed: dict[str, str] | None) -> None:
        """Keep (or with None, forget: back to date order) where the week's prints go."""
        week = self.weeks.setdefault(self.key(year, number), {})
        if placed:
            week["placed"] = dict(placed)  # type: ignore[assignment]
        else:
            week.pop("placed", None)
        if not week:
            self.weeks.pop(self.key(year, number), None)
        self.save()

    def choose(self, year: int, number: int, side: str, name: str | None) -> None:
        for n in (number, number + 1):  # (other pockets now: this week's and the next one's (its back) order goes)
            other = self.weeks.get(self.key(year, n))
            if other is not None and other.pop("placed", None) is not None and not other:
                self.weeks.pop(self.key(year, n), None)
        week = self.weeks.setdefault(self.key(year, number), {})
        if name:
            week[side] = name
        else:
            week.pop(side, None)
        if not week:
            self.weeks.pop(self.key(year, number), None)
        self.save()

    def save(self) -> None:
        import json

        if self.path is None:
            raise OSError("No Project Life folder")
        tmp = self.path.with_name(self.path.name + ".tmp")
        data: dict = {"weeks": dict(sorted(self.weeks.items()))}
        if self.days:
            data["days"] = dict(sorted(self.days.items()))
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)
