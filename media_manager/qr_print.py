"""A video's QR code for the scrapbook (no Qt): its OneDrive link as a square print at Print size's 600 DPI with
the same even white border, saved into the print folder dated to the video's week (so it's with that week's
prints)."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps

from .print_size import BORDER, DPI, free_path

SIZE = 1200  # px: 2 × 2 in at 600 DPI (the user's choice), the border inside it
QUIET = 2    # light modules round the code inside the border (with the border, scanners have room)


def qr_image(link: str, size: int = SIZE) -> Image.Image:
    """The square print: white border, then the code, each module a whole number of pixels (sharp when printed),
    centred."""
    import segno

    code = segno.make(link, error="q", micro=False)  # "q": still reads with a quarter of it scuffed
    modules = code.symbol_size(border=QUIET)[0]
    inner = size - 2 * BORDER
    scale = inner // modules
    if scale < 4:
        raise ValueError("The link is too long for a code this size")
    img = Image.new("1", (modules * scale, modules * scale), 1)
    px = img.load()
    for y, row in enumerate(code.matrix_iter(scale=1, border=QUIET)):
        for x, dark in enumerate(row):
            if dark:
                for dy in range(scale):
                    for dx in range(scale):
                        px[x * scale + dx, y * scale + dy] = 0
    pad = inner - img.width
    img = ImageOps.expand(img.convert("RGB"), (pad // 2, pad // 2, pad - pad // 2, pad - pad // 2), fill="white")
    return ImageOps.expand(img, BORDER, fill="white")


def qr_name(video: str) -> str:
    return f"{Path(video).stem} - QR 2x2.jpg"


def save_qr(video: str, link: str, folder: str, taken: datetime | None, et=None) -> str:  # type: ignore[no-untyped-def]
    """Write the QR print into folder; returns its path."""
    image = qr_image(link)
    os.makedirs(folder, exist_ok=True)
    dest = free_path(Path(folder), qr_name(video))
    exif = Image.Exif()
    if taken is not None:
        stamp = taken.strftime("%Y:%m:%d %H:%M:%S")
        exif[0x0132] = stamp
        exif.get_ifd(0x8769).update({0x9003: stamp, 0x9004: stamp})
    image.save(dest, "JPEG", quality=100, subsampling=0, dpi=(DPI, DPI), exif=exif.tobytes())
    if et is not None:  # where it leads, for later (XMP-dc:Source), and its week's date
        et.write(str(dest), ["-P", f"-XMP-dc:Source={link}"]
                 + ([f"-AllDates={taken:%Y:%m:%d %H:%M:%S}"] if taken is not None else []))
    return str(dest)


def onedrive_path(path: str, root: Path | None) -> str | None:
    """The file's place in OneDrive ("Pictures/2026/Trip/clip.mp4"), or None if it isn't in the OneDrive folder."""
    if root is None:
        return None
    try:
        rel = Path(os.path.abspath(path)).relative_to(Path(os.path.abspath(root)))
    except ValueError:
        return None
    return rel.as_posix()
