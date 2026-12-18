"""Photos › Combine (the user's approved mock-up, option A): 2–4 photos put together into one new photo — side
by side (same height), stacked (same width) or a grid of two across — with a gap between them, nothing cropped
and nothing made bigger than it is. The new photo is saved beside the first one; the originals stay."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

LAYOUTS = ("side", "stacked", "grid")
MAX_PHOTOS = 4
GAP = 40  # px of the combined photo


@dataclass
class Combine:
    layout: str = "side"
    gap: int = GAP
    colour: tuple[int, int, int] = (255, 255, 255)


def open_upright(path: str) -> Image.Image:
    from photo_manager.core import thumbs  # noqa: F401  (opens HEIC too)

    with Image.open(path) as im:
        return ImageOps.exif_transpose(im).convert("RGB")


def _same_height(ims: list[Image.Image]) -> list[Image.Image]:
    h = min(i.height for i in ims)
    return [i if i.height == h else i.resize((max(1, round(i.width * h / i.height)), h), Image.Resampling.LANCZOS)
            for i in ims]


def _same_width(ims: list[Image.Image]) -> list[Image.Image]:
    w = min(i.width for i in ims)
    return [i if i.width == w else i.resize((w, max(1, round(i.height * w / i.width))), Image.Resampling.LANCZOS)
            for i in ims]


def _row(ims: list[Image.Image], gap: int, colour) -> Image.Image:  # type: ignore[no-untyped-def]
    ims = _same_height(ims)
    out = Image.new("RGB", (sum(i.width for i in ims) + gap * (len(ims) - 1), ims[0].height), colour)
    x = 0
    for i in ims:
        out.paste(i, (x, 0))
        x += i.width + gap
    return out


def _column(ims: list[Image.Image], gap: int, colour) -> Image.Image:  # type: ignore[no-untyped-def]
    ims = _same_width(ims)
    out = Image.new("RGB", (ims[0].width, sum(i.height for i in ims) + gap * (len(ims) - 1)), colour)
    y = 0
    for i in ims:
        out.paste(i, (0, y))
        y += i.height + gap
    return out


def combine(ims: list[Image.Image], how: Combine) -> Image.Image:
    """The photos (in this order) put together."""
    if not ims:
        raise ValueError("No photos to combine")
    gap, colour = max(0, int(how.gap)), tuple(how.colour)
    if how.layout == "stacked":
        return _column(ims, gap, colour)
    if how.layout == "grid" and len(ims) > 2:
        # every photo the same height, two to a row; a row with one photo is centred under the others
        ims = _same_height(ims)
        rows = [_row(ims[i:i + 2], gap, colour) for i in range(0, len(ims), 2)]
        width = max(r.width for r in rows)
        out = Image.new("RGB", (width, sum(r.height for r in rows) + gap * (len(rows) - 1)), colour)
        y = 0
        for r in rows:
            out.paste(r, ((width - r.width) // 2, y))
            y += r.height + gap
        return out
    return _row(ims, gap, colour)


def preview(paths: list[str], how: Combine, side: int = 1400) -> Image.Image:
    """A quick look: each photo made small first, the gap scaled with it."""
    ims = []
    for p in paths:
        im = open_upright(p)
        im.thumbnail((side, side))
        ims.append(im)
    full = [Image.open(p).size for p in paths]
    scale = min(min(i.size) / max(1, min(f)) for i, f in zip(ims, full, strict=True))
    return combine(ims, Combine(how.layout, round(how.gap * scale), how.colour))


def new_path(first: str) -> str:
    from music_manager.core.fileops import unique_path

    stem = os.path.splitext(os.path.basename(first))[0]
    return str(unique_path(Path(os.path.dirname(first)) / f"{stem} - combined.jpg"))


def save(paths: list[str], how: Combine) -> str:
    """The combined photo, full size, as a JPG beside the first photo; its EXIF (date taken…) is the first
    photo's, standing upright. Returns its path."""
    out = combine([open_upright(p) for p in paths], how)
    dest = new_path(paths[0])
    exif = None
    try:
        with Image.open(paths[0]) as first:
            exif = first.getexif()
            exif.get_ifd(0x8769)  # (the Exif IFD, where the date taken is, read so it's written too)
            exif[0x0112] = 1  # upright already
    except (OSError, ValueError):
        exif = None
    kwargs = {"quality": 95, "subsampling": 0}
    if exif is not None:
        kwargs["exif"] = exif.tobytes()
    out.save(dest, "JPEG", **kwargs)
    return dest
