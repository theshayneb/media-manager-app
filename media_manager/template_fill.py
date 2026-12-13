"""Filling a Photo Template's photo spots with photos (the user's approved mock-up; no Qt).

A template is a PSD whose layers named "photo" are its spots (layouts.psd_spots). Each spot gets a photo, cropped to
fill it (like CSS "cover"), moved and zoomed by the user (Placement). The card is the template's flattened picture
with the photos on top of their spots, at 600 DPI at the size in the template's name ("3x4 - …" = 3 × 4 in), saved
as "<template> - MM-DD-YYYY.jpg" in the Project Life folder with photo 1's date taken and label. The template itself
is never changed. (The Fill view draws PSDs from their layers instead: template_layers/template_paint, and saves
the card as a Print size print copy: print_box, default_size, write_card.)
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image

from . import layouts
from .layouts import Pocket
from .print_size import free_path

if TYPE_CHECKING:
    from photo_manager.core.exiftool import ExifTool

DPI = 600


@dataclass
class Placement:
    """A photo in a spot: zoom 1 = just covers it; (cx, cy) = the middle of what shows, as fractions of the photo."""
    path: str
    zoom: float = 1.0
    cx: float = 0.5
    cy: float = 0.5


def describe_shapes(shapes: list[str]) -> str:
    return ", ".join(f"{shapes.count(s)} {s}" for s in layouts.SHAPES if s in shapes)


def fits(spots: list[Pocket], shapes: list[str]) -> tuple[bool, str]:
    """The selected photos against a template's spots, by count only: any photo goes into any spot, cropped to it
    like a clipping mask (the user's choice; first_placements still puts a photo of the spot's shape first)."""
    if not spots:
        return False, "no photo spots"
    spare = len(shapes) - len(spots)
    if spare < 0:
        return False, f"needs {-spare} more photo{'' if spare == -1 else 's'}"
    if spare:
        return True, f"✓ fits ({spare} left over)"
    return True, f"✓ fits your {len(shapes)} photo{'' if len(shapes) == 1 else 's'}"


def first_placements(spots: list[Pocket], photos: list[tuple[str, str | None]]) -> list[Placement | None]:
    """Photos (path, shape) into the spots in order, each spot taking the first photo of its shape (else any)."""
    left = list(photos)
    out: list[Placement | None] = []
    for spot in spots:
        pick = next((p for p in left if p[1] == spot.shape), left[0] if left else None)
        if pick is None:
            out.append(None)
            continue
        left.remove(pick)
        out.append(Placement(pick[0]))
    return out


def crop_box(photo: tuple[int, int], spot: tuple[float, float], place: Placement) -> tuple[float, float, float, float]:
    """The part of the photo (in its pixels) that shows in a spot of that size."""
    pw, ph = photo
    sw, sh = spot
    ratio = sw / sh if sh else 1.0
    w, h = (pw, pw / ratio) if pw / ph < ratio else (ph * ratio, ph)  # the biggest of the spot's shape
    zoom = max(1.0, place.zoom)
    w, h = w / zoom, h / zoom
    x = min(max(place.cx * pw - w / 2, 0), pw - w)
    y = min(max(place.cy * ph - h / 2, 0), ph - h)
    return x, y, x + w, y + h


def moved(place: Placement, photo: tuple[int, int], spot: tuple[float, float], dx: float, dy: float) -> None:
    """Drag inside a spot by (dx, dy) spot pixels: the photo follows the mouse (and stays covering the spot)."""
    x0, y0, x1, y1 = crop_box(photo, spot, place)
    per = (x1 - x0) / spot[0] if spot[0] else 1.0  # photo pixels per spot pixel
    pw, ph = photo
    w, h = x1 - x0, y1 - y0
    cx = (x0 + w / 2 - dx * per) / pw
    cy = (y0 + h / 2 - dy * per) / ph
    place.cx = min(max(cx, w / 2 / pw), 1 - w / 2 / pw)
    place.cy = min(max(cy, h / 2 / ph), 1 - h / 2 / ph)


def open_photo(path: str, size: int | None = None) -> Image.Image:
    from photo_manager.core.thumbs import open_image

    return open_image(path, size).convert("RGB")


def template_picture(path: str) -> Image.Image:
    from photo_manager.core.thumbs import open_image

    image = open_image(path)  # a PSD's flattened picture (as saved), or the picture
    return image.convert("RGB")


_SIZE = re.compile(r"\s*(\d+)\s*[x×]\s*(\d+)", re.IGNORECASE)


def card_pixels(name: str, template: tuple[int, int]) -> tuple[int, int]:
    """The card's size at 600 DPI: the inches its name starts with ("3x4 - …"), turned like the template;
    else the template's own pixels."""
    m = _SIZE.match(name)
    tw, th = template
    if not m:
        return tw, th
    a, b = int(m.group(1)), int(m.group(2))
    short, long = sorted((a, b))
    w, h = (short, long) if tw < th else (long, short) if tw > th else (a, b)
    return w * DPI, h * DPI


def render(template: Image.Image, spots: list[Pocket], places: list[Placement | None], size: tuple[int, int],
           photos: dict[str, Image.Image] | None = None) -> Image.Image:
    """The card: the template at size, each photo cropped into its spot."""
    card = template.convert("RGB").resize(size, Image.Resampling.LANCZOS)
    photos = photos or {}
    for spot, place in zip(spots, places, strict=False):
        if place is None:
            continue
        photo = photos.get(place.path) or open_photo(place.path)
        photos[place.path] = photo
        left, top = round(spot.x * size[0]), round(spot.y * size[1])
        right, bottom = round((spot.x + spot.w) * size[0]), round((spot.y + spot.h) * size[1])
        w, h = max(1, right - left), max(1, bottom - top)
        box = crop_box(photo.size, (w, h), place)
        piece = photo.resize((w, h), Image.Resampling.LANCZOS, box=box)
        card.paste(piece, (left, top))
    return card


def card_name(template: str, taken: datetime | None, size: str = "") -> str:
    """"<template> - MM-DD-YYYY.jpg"; size: the Print size chosen, put in place of the size the name starts with."""
    stem = Path(template).stem
    if size:
        m = _SIZE.match(stem)
        stem = f"{size}{stem[m.end():]}" if m else f"{size} - {stem}"
    return f"{stem} - {taken:%m-%d-%Y}.jpg" if taken else f"{stem}.jpg"


def default_size(name: str, template: tuple[int, int]) -> str:
    """The Print size a template starts with: the size its name starts with ("6x4 - …", or turned), else the one
    nearest its shape."""
    from .print_size import BY_NAME, SIZES

    m = _SIZE.match(name)
    if m:
        for key in (f"{m.group(1)}x{m.group(2)}", f"{m.group(2)}x{m.group(1)}"):
            size = BY_NAME.get(key)
            if size is not None and (size.width >= size.height) == (template[0] >= template[1]):
                return key
        for key in (f"{m.group(1)}x{m.group(2)}", f"{m.group(2)}x{m.group(1)}"):
            if key in BY_NAME:
                return key
    ratio = template[0] / template[1] if template[1] else 1.0
    return min(SIZES, key=lambda s: abs(s.ratio(False) - ratio)).name


def print_box(template: tuple[int, int], ratio: float, at: tuple[float, float] = (0.5, 0.5)
              ) -> tuple[float, float, float, float]:
    """Print size's frame on the card (template px): as big as the shape allows; at = where it sits in the room
    left over (0 = left/top, 1 = right/bottom)."""
    w, h = template
    bw, bh = (w, w / ratio) if w / ratio <= h else (h * ratio, h)
    x0, y0 = (w - bw) * min(max(at[0], 0.0), 1.0), (h - bh) * min(max(at[1], 0.0), 1.0)
    return x0, y0, x0 + bw, y0 + bh


def write_card(card: Image.Image, name: str, folder: str, taken: datetime | None, label: str = "",
               et: ExifTool | None = None) -> str:
    """Save a finished card as name in folder (never over another): 600 DPI, its date taken and label."""
    os.makedirs(folder, exist_ok=True)
    dest = free_path(Path(folder), name)
    exif = Image.Exif()
    if taken is not None:
        stamp = taken.strftime("%Y:%m:%d %H:%M:%S")
        exif[0x0132] = stamp
        exif.get_ifd(0x8769).update({0x9003: stamp, 0x9004: stamp})
    card.convert("RGB").save(dest, "JPEG", quality=100, subsampling=0, dpi=(DPI, DPI), exif=exif.tobytes())
    if et is not None and label:  # its label (December Daily's view finds it by that)
        from photo_manager.core.metadata import label_args

        error = et.write(str(dest), label_args(label))
        if error and "Nothing to do" not in error:
            raise OSError(f"Couldn't write its label: {error}")
    return str(dest)


def save_card(template: str, spots: list[Pocket], places: list[Placement | None], folder: str,
              taken: datetime | None, label: str = "", et: ExifTool | None = None) -> str:
    """Render and save the card into folder (the Project Life folder); returns its path."""
    picture = template_picture(template)
    size = card_pixels(Path(template).stem, picture.size)
    card = render(picture, spots, places, size)
    return write_card(card, card_name(template, taken), folder, taken, label, et)
