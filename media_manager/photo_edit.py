"""Light photo editing: colour balance (blue/yellow, green/red), contrast, shadows and highlights.

All five are curves applied to each colour channel (a lookup table), so the preview updates as you drag
and a full-size photo saves in a moment. Saving works like Photo Manager's crop: the edited photo takes the
original's name (HEIC becomes JPG), every tag is copied over (dates, keywords, labels, GPS) and the original
goes to the Recycle Bin.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, ImageOps

from photo_manager.core import thumbs  # noqa: F401  (registers the HEIC opener)
from photo_manager.core.crop import _flatten, _save_params
from photo_manager.core.fileops import unique_path
from photo_manager.core.metadata import EDITED_MARK

if TYPE_CHECKING:
    from photo_manager.core.exiftool import ExifTool

EDITABLE = {".jpg", ".jpeg", ".png", ".heic", ".heif"}
SAVED_AS_JPG = {".heic", ".heif"}


@dataclass
class Adjustments:
    """Each from -100 to 100; 0 = unchanged."""

    yellow: int = 0      # Blue (-) <-> Yellow (+)
    brightness: int = 0  # Darker (-) <-> Brighter (+): the mid-tones; black and white stay put
    red: int = 0         # Green (-) <-> Red (+)
    contrast: int = 0    # Less (-) <-> More (+)
    shadows: int = 0     # Darker (-) <-> Lighter (+)
    highlights: int = 0  # Darker (-) <-> Brighter (+)
    sharpness: int = 0   # 0 (none) .. 100
    clarity: int = 0     # Softer (-) <-> More punch (+): contrast in the mid-tones over larger areas
    noise: int = 0       # Noise reduction, 0 (none) .. 100: smooths the grain brightening brings out
    # Saturation, less colour (-) <-> more colour (+): all colours, then one colour each (see SATURATION).
    sat_all: int = 0
    sat_red: int = 0
    sat_orange: int = 0
    sat_yellow: int = 0
    sat_green: int = 0
    sat_aqua: int = 0
    sat_blue: int = 0
    sat_purple: int = 0
    sat_pink: int = 0

    def unchanged(self) -> bool:
        return not any(vars(self).values())

    def tones_unchanged(self) -> bool:
        return not any((self.yellow, self.red, self.brightness, self.contrast, self.shadows, self.highlights))

    def detail_unchanged(self) -> bool:
        return not (self.sharpness or self.clarity or self.noise)

    def saturation_unchanged(self) -> bool:
        return not any(v for k, v in vars(self).items() if k.startswith("sat_"))


@dataclass(frozen=True)
class Turn:
    """Rotate and flip: the photo mirrored left-right (if mirror), then turned clockwise quarter × 90°.
    Every mix of ↻, Flip horizontal and Flip vertical comes down to one of these eight."""

    quarter: int = 0
    mirror: bool = False

    def unchanged(self) -> bool:
        return self.quarter % 4 == 0 and not self.mirror

    def rotated(self) -> "Turn":
        """↻: 90° clockwise more."""
        return Turn((self.quarter + 1) % 4, self.mirror)

    def flipped(self, vertical: bool = False) -> "Turn":
        """The picture as it is now, mirrored left-right (or top-bottom)."""
        return Turn(((2 if vertical else 0) - self.quarter) % 4, not self.mirror)

    def image(self, image: Image.Image) -> Image.Image:
        if self.mirror:
            image = ImageOps.mirror(image)
        for _ in range(self.quarter % 4):
            image = image.transpose(Image.Transpose.ROTATE_270)  # 90° clockwise
        return image

    def size(self, w: int, h: int) -> tuple[int, int]:
        return (h, w) if self.quarter % 2 else (w, h)

    def box_back(self, box: tuple, w: int, h: int) -> tuple[int, int, int, int]:
        """A box (left, top, right, bottom) on the turned picture -> the same part of the photo as it is
        (w × h, upright), for cropping the file."""
        corners = [(box[0], box[1]), (box[2], box[3])]
        cw, ch = self.size(w, h)
        for _ in range(self.quarter % 4):  # undo each 90° clockwise turn
            corners = [(y, cw - x) for x, y in corners]
            cw, ch = ch, cw
        if self.mirror:
            corners = [(w - x, y) for x, y in corners]
        xs, ys = [round(x) for x, _ in corners], [round(y) for _, y in corners]
        return min(xs), min(ys), max(xs), max(ys)


# The colours with a saturation slider: (field, name, hue in degrees, how far either side it reaches).
SATURATION = [
    ("sat_red", "Red", 0, 25), ("sat_orange", "Orange", 30, 20), ("sat_yellow", "Yellow", 55, 25),
    ("sat_green", "Green", 120, 45), ("sat_aqua", "Aqua", 180, 30), ("sat_blue", "Blue", 220, 35),
    ("sat_purple", "Purple", 275, 30), ("sat_pink", "Pink", 320, 30),
]


def can_edit(path: str) -> bool:
    return Path(path).suffix.lower() in EDITABLE


# How far each slider's end goes (0.4.1: about twice 0.4.0's, at the user's request).
WARM = (0.20, 0.12, -0.40)    # red, green, blue change at Yellow +100
TINT = (0.30, -0.24, 0.0)     # at Red +100
CONTRAST_UP, CONTRAST_DOWN = 1.2, 0.8
LIFT = 0.7                    # shadows / highlights
SHADOW_REACH = 0.55           # shadows only changes tones darker than this (0.4.x+: mid-tones stay as they are)
BRIGHTNESS = 0.8              # at +100 the mid-tones' curve is x ** 0.57


def channel_gains(yellow: float, red: float) -> tuple[float, float, float]:
    """The red, green and blue multipliers for the two colour sliders (each -1..1)."""
    return tuple(1 + w * yellow + t * red for w, t in zip(WARM, TINT, strict=True))  # type: ignore[return-value]


def lookup_table(a: Adjustments) -> list[int]:
    """768 values: the R, G and B curves, for Image.point."""
    gains = channel_gains(a.yellow / 100, a.red / 100)
    c = a.contrast / 100
    contrast = 1 + (CONTRAST_UP if c >= 0 else CONTRAST_DOWN) * c
    shadows, highlights = LIFT * a.shadows / 100, LIFT * a.highlights / 100
    table: list[int] = []
    for gain in gains:
        for v in range(256):
            x = min(1.0, v / 255 * gain)
            if a.brightness:
                x = x ** (2 ** (-BRIGHTNESS * a.brightness / 100))  # a curve: brighter/darker mid-tones
            x = shadow_curve(x, shadows)                       # the dark part only, not pure black
            x = highlight_curve(x, highlights)                 # the bright part only, not pure white
            x = (x - 0.5) * contrast + 0.5
            table.append(max(0, min(255, round(x * 255))))
    return table


def _shadow_bump(x: float) -> float:
    """How much Shadows lifts a tone (0..1): most around 0.18, nothing at black or from SHADOW_REACH up."""
    return 4 * x * (1 - x / SHADOW_REACH) ** 2 if x < SHADOW_REACH else 0.0


def shadow_curve(x: float, amount: float) -> float:
    """Shadows: lighter (amount > 0) lifts the dark tones; darker deepens them, never crushing them to black.
    Mid-tones and brights stay as they are (before, +100 lifted mid-grey by 44 of 255 levels)."""
    if amount >= 0:
        return x + amount * _shadow_bump(x)
    weight = (1 - x / SHADOW_REACH) ** 2 if x < SHADOW_REACH else 0.0
    return x * (1 + amount / LIFT * weight)


def highlight_curve(x: float, amount: float) -> float:
    """Highlights, the mirror of Shadows: darker (amount < 0) tames the bright tones; brighter lifts them, never
    blowing them out to white. Mid-tones and darks stay as they are (before, ±100 moved mid-grey 44 levels)."""
    return 1 - shadow_curve(1 - x, -amount)


# ------------------------------------------------------------------ auto and white balance
def _slider(value: float) -> int:
    return max(-100, min(100, round(value * 100)))


def neutral(r: float, g: float, b: float) -> tuple[int, int]:
    """The Blue/Yellow and Green/Red values that make a colour (r, g, b) grey."""
    if min(r, g, b) <= 0:
        return 0, 0
    # r*gain_r = g*gain_g = b*gain_b, with gain = 1 + WARM*w + TINT*t: two straight-line equations in w, t.
    (wr, wg, wb), (tr, tg, tb) = WARM, TINT
    a1, b1, c1 = wr * r - wg * g, tr * r - tg * g, g - r
    a2, b2, c2 = wg * g - wb * b, tg * g - tb * b, b - g
    det = a1 * b2 - a2 * b1
    if abs(det) < 1e-9:
        return 0, 0
    w = (c1 * b2 - c2 * b1) / det
    t = (a1 * c2 - a2 * c1) / det
    return _slider(w), _slider(t)


def white_balance_at(image: Image.Image, x: int, y: int, radius: int = 3) -> tuple[int, int]:
    """Blue/Yellow and Green/Red that make the spot around (x, y) white/grey."""
    from PIL import ImageStat

    box = (max(0, x - radius), max(0, y - radius), min(image.width, x + radius + 1), min(image.height, y + radius + 1))
    r, g, b = ImageStat.Stat(image.convert("RGB").crop(box)).mean[:3]
    return neutral(r, g, b)


def _percentile(histogram: list[int], fraction: float) -> int:
    total, running = sum(histogram), 0
    for value, count in enumerate(histogram):
        running += count
        if running >= total * fraction:
            return value
    return 255


def auto(image: Image.Image) -> dict[str, int]:
    """A suggestion for every slider from the photo itself:
    colour: the mid-tones should average out grey (a bit less than fully, so sunsets stay warm);
    contrast: the darkest and brightest 1% should come near black and white;
    shadows: lift the darkest tenth if it's very dark; highlights: tame the brightest tenth if near white
    (or brighten it a little in a dull photo)."""
    from PIL import ImageStat

    small = image.convert("RGB")
    small.thumbnail((400, 400))
    lum = small.convert("L")
    mid = lum.point(lambda v: 255 if 30 <= v <= 225 else 0)
    stat = ImageStat.Stat(small, mid) if mid.getbbox() else ImageStat.Stat(small)
    yellow, red = neutral(*stat.mean[:3])
    out = {"yellow": round(yellow * 0.8), "red": round(red * 0.8)}

    hist = lum.histogram()
    low, high = _percentile(hist, 0.01), _percentile(hist, 0.99)
    spread = high - low
    factor = max(0.7, min(1.5, 235 / spread)) if spread >= 30 else 1.0  # a near-flat picture is left alone
    out["contrast"] = _slider((factor - 1) / (CONTRAST_UP if factor >= 1 else CONTRAST_DOWN))

    # Brightness, gently: the middle of the photo should come out a little below middle grey.
    import math

    middle = _percentile(hist, 0.5) / 255
    if spread >= 30 and 0.02 < middle < 0.98:
        exponent = math.log(0.45) / math.log(middle)
        out["brightness"] = max(-60, min(60, _slider(-math.log2(exponent) / BRIGHTNESS * 0.7)))
    else:
        out["brightness"] = 0

    x = _percentile(hist, 0.10) / 255
    shape = LIFT * _shadow_bump(x)
    out["shadows"] = _slider((0.18 - x) / shape) if x < 0.18 and shape > 0.01 else 0
    out["shadows"] = max(0, out["shadows"])

    x = _percentile(hist, 0.90) / 255
    darker = LIFT * _shadow_bump(1 - x)                                    # how far -100 takes it down
    y = 1 - x
    brighter = y * ((1 - y / SHADOW_REACH) ** 2 if y < SHADOW_REACH else 0.0)  # how far +100 takes it up
    if x > 0.86 and darker > 0.01:
        out["highlights"] = min(0, _slider((0.82 - x) / darker))
    elif x < 0.62 and brighter > 0.01 and spread >= 30:
        out["highlights"] = max(0, min(40, _slider((0.70 - x) / brighter)))
    else:
        out["highlights"] = 0

    # Detail, gently: a soft photo (little edge detail) gets more sharpening; a flat one a little more clarity.
    from PIL import ImageFilter

    look = image.convert("L")
    look.thumbnail((800, 800))
    edges = ImageStat.Stat(look.filter(ImageFilter.FIND_EDGES)).mean[0]
    out["sharpness"] = max(10, min(40, round(45 - 2 * edges)))
    middle = ImageStat.Stat(look, look.point(lambda v: 255 if 40 <= v <= 215 else 0)).stddev[0] \
        if look.point(lambda v: 255 if 40 <= v <= 215 else 0).getbbox() else 0
    out["clarity"] = 25 if middle < 35 else 12
    out["noise"] = 0  # (left to the user: how much grain is too much is a matter of taste)
    if spread < 30:  # a near-flat picture is left alone
        out["sharpness"] = out["clarity"] = 0
    return out


def saturation_table(a: Adjustments) -> list[int]:
    """For each of Pillow's 256 hues: how much to multiply saturation by, times 127 (so 0..2 fits in 0..254)."""
    import math

    table = []
    for h in range(256):
        degrees = h / 256 * 360
        gain = 1 + a.sat_all / 100
        for key, _name, centre, reach in SATURATION:
            amount = getattr(a, key) / 100
            if amount:
                distance = min(abs(degrees - centre), 360 - abs(degrees - centre))
                if distance < reach:
                    gain += amount * (0.5 + 0.5 * math.cos(math.pi * distance / reach))  # a smooth bump
        table.append(max(0, min(254, round(max(0.0, min(2.0, gain)) * 127))))
    return table


def saturate(image: Image.Image, a: Adjustments) -> Image.Image:
    """Per-colour saturation: in HSV, each pixel's saturation times the gain for its hue."""
    from PIL import ImageChops

    h, sat, v = image.convert("RGB").convert("HSV").split()
    gain = h.point(saturation_table(a))
    sat = ImageChops.multiply(sat, gain).point(lambda x: min(255, round(x * 255 / 127)))
    return Image.merge("HSV", (h, sat, v)).convert("RGB")


def detail(image: Image.Image, a: Adjustments, cache: dict | None = None) -> Image.Image:
    """Clarity and Sharpness. Their sizes follow the picture's size, so the screen-sized preview looks like
    the full-size photo it's saved as (about 4 px sharpening on a 4032 px phone photo). cache keeps the
    blurred copy and the mid-tone mask between previews while only these two sliders move."""
    import math

    from PIL import ImageFilter

    cache = cache if cache is not None else {}
    long_side = max(image.size)
    if a.noise:  # first, so Clarity and Sharpness don't make the grain stronger
        if cache.get("noise_for") != a.noise:
            cache["noise_for"], cache["denoised"] = a.noise, reduce_noise(image, a.noise)
            cache.pop("blur", None)  # (Clarity's blurred copy is of the denoised picture)
        image = cache["denoised"]
    if a.clarity:
        if "blur" not in cache:
            cache["blur"] = image.filter(ImageFilter.GaussianBlur(max(4.0, long_side / 60)))
            cache["mids"] = image.convert("L").point(lambda v: round(255 * math.sin(math.pi * v / 255)))
        # Away from the blurred copy = more local contrast (punch); towards it = softer. Mid-tones only.
        amount = a.clarity / 100 * (0.6 if a.clarity > 0 else 0.5)
        moved = Image.blend(cache["blur"], image, 1 + amount) if amount > 0 else \
            Image.blend(image, cache["blur"], -amount)
        image = Image.composite(moved, image, cache["mids"])
    if a.sharpness:
        # 0.5.1: about 4 px on a 4032 px phone photo, up to 4x (0.4.3's 1.3 px with a threshold did next to nothing)
        radius = max(0.8, long_side / 1000)
        image = image.filter(ImageFilter.UnsharpMask(radius=radius, percent=round(a.sharpness * 4), threshold=1))
    return image


def reduce_noise(image: Image.Image, amount: int) -> Image.Image:
    """Noise reduction (0..100): OpenCV's non-local means (smooths grain and colour speckles, keeps edges); its
    sizes follow the picture's size, as Sharpness's do. Without OpenCV: a gentle median filter."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        from PIL import ImageFilter

        return Image.blend(image, image.filter(ImageFilter.MedianFilter(3)), min(1.0, amount / 60))
    strength = 2 + amount / 100 * 14            # 2 (a touch) .. 16 (strong)
    scale = max(1.0, max(image.size) / 2000)
    template = 7
    search = 15 if scale <= 1.5 else 21
    bgr = cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2BGR)
    out = cv2.fastNlMeansDenoisingColored(bgr, None, strength, strength * 1.2, template, search)
    return Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))


def apply(image: Image.Image, a: Adjustments, cache: dict | None = None) -> Image.Image:
    """All the adjustments. cache (the Edit window's) keeps the work before Clarity/Sharpness while only
    those move, so dragging them stays quick."""
    if a.unchanged():
        return image
    alpha = image.getchannel("A") if image.mode == "RGBA" else None
    key = tuple(v for k, v in vars(a).items() if k not in ("sharpness", "clarity", "noise"))
    if cache is not None and cache.get("key") == key and cache.get("source") is image:
        rgb = cache["base"]
    else:
        rgb = image.convert("RGB")
        if not a.tones_unchanged():
            rgb = rgb.point(lookup_table(a))
        if not a.saturation_unchanged():
            rgb = saturate(rgb, a)
        if cache is not None:
            cache.clear()
            cache.update(key=key, source=image, base=rgb)
    if not a.detail_unchanged():
        rgb = detail(rgb, a, cache)
    if alpha is not None:
        rgb = rgb.copy()
        rgb.putalpha(alpha)
    return rgb


def save_edit(path: str, a: Adjustments, et: "ExifTool | None" = None, turn: Turn = Turn(),
              steps: list | None = None, dpi: float = 300, blur=None,
              copy_to: str = "") -> str:  # type: ignore[no-untyped-def]
    """Apply a (and the rotate/flip) to the photo; returns where it is now (a HEIC comes back as .jpg).
    With steps (Edit's Text and Fill, card_edit): they're done last, at full size, and the result is saved as a copy
    ("<name> - journaled.jpg"): the blank card stays (the user's choice).
    copy_to (a card from the Obsidian notes, 0.7.133): never changed; the result is a copy in that folder."""
    from . import protect

    if not copy_to:
        protect.check(path)  # (a card in the Obsidian vault is never changed: the user's rule)
    src_path = Path(path)
    as_jpg = src_path.suffix.lower() in SAVED_AS_JPG
    with Image.open(path) as src:
        src_fmt = src.format or ""
        src.seek(0)
        upright = ImageOps.exif_transpose(src)  # before _save_params resets Orientation
        out_fmt = "JPEG" if as_jpg else {"MPO": "JPEG"}.get(src_fmt, src_fmt) or "PNG"
        params = _save_params(out_fmt, src)
        exif = src.getexif()
        exif[0x0112] = 1
        exif[0x000B] = EDITED_MARK  # ProcessingSoftware (ExifTool writes it again below, after copying tags)
        if out_fmt in ("JPEG", "PNG", "WEBP"):
            params["exif"] = exif.tobytes()
    if blur is not None:  # Blur background (blur.Blur): first, on the photo as it is
        from .blur import apply_blur

        upright = apply_blur(upright, blur)
    image = turn.image(apply(upright, a))
    if steps:
        from .card_edit import apply_steps

        image = apply_steps(image, steps, dpi / 72)
    if out_fmt == "JPEG":
        image = _flatten(image)
    ext = ".jpg" if as_jpg else src_path.suffix
    tmp = (Path(copy_to) if copy_to else src_path.parent) / f"{src_path.stem}.editing{ext}"
    if copy_to:  # (a new copy: always saved, under a free name; 0.7.140)
        protect.made(str(tmp))
    try:
        image.save(tmp, out_fmt, **params)
        if et is not None:
            error = et.write(str(tmp), [
                "-TagsFromFile", path, "-all:all", "-unsafe", "-icc_profile",
                *(["--XMP:Label"] if protect.protected(path) else []),  # (a card's label sorts the library: 0.7.165)
                "-FileCreateDate<FileCreateDate", "-FileModifyDate<FileModifyDate",
                "-Orientation#=1", f"-ExifImageWidth={image.width}", f"-ExifImageHeight={image.height}",
                f"-EXIF:ProcessingSoftware={EDITED_MARK}",  # the ✨ in Photos' corner
                "-ThumbnailImage=", "-PreviewImage=",
            ])
            if error and "Nothing to do" not in error:
                raise OSError(f"Couldn't copy the photo's details (dates, keywords, labels): {error}")
        if copy_to:  # (a card in the vault: its picture stays as it is; the copy goes to the album's folder)
            from .card_edit import COPY_SUFFIX, _free

            dest = _free(Path(copy_to) / f"{src_path.stem}{COPY_SUFFIX if steps else ' - edited'}{ext}")
            os.replace(tmp, dest)
            return str(dest)
        if steps:  # a copy: the original stays as it is
            from .card_edit import copy_path

            dest = copy_path(str(src_path.with_suffix(".jpg") if as_jpg else src_path))
            os.replace(tmp, dest)
            return str(dest)
        dest = unique_path(src_path.with_suffix(".jpg")) if as_jpg else src_path
        from send2trash import send2trash

        send2trash(path)
        os.replace(tmp, dest)
        return str(dest)
    finally:
        if tmp.exists():
            tmp.unlink()


# ------------------------------------------------------------------ in Photos
def edit_selected(photos) -> None:  # type: ignore[no-untyped-def]
    """The Edit button / Shift+E: start editing the selected photo, or (while editing) close the Edit view."""
    mode = getattr(photos, "edit_mode", None)
    if mode is not None:
        mode.toggle()


def save_in_photos(photos, path: str, adjustments: Adjustments,  # type: ignore[no-untyped-def]
                   turn: Turn = Turn(), steps: list | None = None, dpi: float = 300, then=None,
                   blur=None) -> None:
    """Write the edit (on Photos' file thread) and show the result in the grid. With steps (Text, Fill): a copy.
    then(new_path): after it's saved (Edit's "Save, keep editing" opens what was saved)."""
    from PySide6.QtWidgets import QMessageBox

    et = photos.et
    photos.status.setText("Saving the edited photo…")
    keep = getattr(photos, "copy_edits_to", None)  # (Media Manager: a card from Obsidian → card_library)
    try:
        copy_to = keep(path) if keep is not None else ""
    except OSError as exc:
        QMessageBox.information(photos, "Edit", str(exc))
        photos.status.setText("Edit not saved.")
        return
    card = bool(copy_to)
    if steps and not copy_to:  # text or a picture added: a copy in Project Life (the user's rule), like Print size
        journal = getattr(photos, "journal_folder", None)
        copy_to = journal() if journal is not None else ""  # (no Project Life folder: beside the original)

    def done(new_path, error: str | None) -> None:  # type: ignore[no-untyped-def]
        if error:
            QMessageBox.warning(photos, "Edit", f"The edit wasn't saved:\n{error}")
            photos.status.setText("Edit not saved.")
            return
        here = bool(photos.model.folder) and \
            os.path.normcase(os.path.dirname(new_path)) == os.path.normcase(os.path.normpath(photos.model.folder))
        if copy_to and not here:  # a copy in Project Life (not in this list); the original is as it was
            what = "The card in Obsidian" if card else "The original"
            photos.status.setText(f"Saved a copy in {os.path.basename(os.path.normpath(copy_to))}: "
                                  f"{os.path.basename(new_path)}. {what} is as it was.")
            if then is not None:
                then(new_path)
            return
        if steps or copy_to:  # the copy, in this folder (selected)
            photos.model.add_path(new_path)
            photos.regroup(select=[new_path], current=new_path)
            photos._show_count()
            photos._load_meta([new_path])
            photos.refresh_sidebar()
            photos.status.setText(f"Saved {os.path.basename(new_path)}. The original is as it was.")
            if then is not None:
                then(new_path)
            return
        if os.path.normcase(new_path) == os.path.normcase(path):
            photos.model.refresh_file(new_path)
            photos.model.reload_thumb(new_path)
        else:  # a HEIC is a JPG now
            selected = photos.grid.selected_paths()
            photos.model.remove_paths([path])
            photos.model.add_path(new_path)
            keep = [new_path if os.path.normcase(p) == os.path.normcase(path) else p for p in selected]
            photos.regroup(select=keep or [new_path], current=keep[0] if keep else new_path)
            photos._show_count()
            mode = getattr(photos, "edit_mode", None)
            if mode is not None:
                mode.renamed(path, new_path)
        photos._load_meta([new_path])
        if photos.previewing:
            photos._preview_show_current()
        photos.refresh_sidebar()
        photos.status.setText("Saved the edit. The original is in the Recycle Bin.")
        if then is not None:
            then(new_path)

    photos.bg.run(lambda: save_edit(path, adjustments, et, turn, steps, dpi, blur, copy_to), done)
