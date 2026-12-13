"""A Photo Template's layers (the user's request: "respect" the templates' clipping masks and editable text).

A PSD is read with psd-tools and cut into pieces, bottom to top:
- "slab": every ordinary layer between two special ones, flattened (effects included) into one transparent picture;
- "spot": a photo spot (a layer named with "photo", as layouts.psd_spots): the photo is drawn there, cut to the
  spot layer's own shape (its alpha), so a tilted spot, a circle, or a banner above the photos all come out right;
- "text": a live text layer: its own picture as Photoshop drew it until its text is changed, then drawn by Qt
  (card_edit.TextStep) with the template's font, size, colour, tracking and alignment.
The pieces are kept in cache_dir()/templates (building them takes seconds for a big template), keyed by the file's
path, size and time. Any other template (PNG/JPG, or a PSD psd-tools can't read) is one slab with rectangular spots.

No Qt here: the pieces are PIL pictures; template_paint draws them.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from PIL import Image

from .layouts import Pocket

VERSION = 1


@dataclass
class TextInfo:
    text: str
    font: str              # the template's font (its PostScript name, "Montserrat-Regular")
    size: float            # px in the template
    colour: str            # "#rrggbb"
    align: str             # card_edit.ALIGNS
    tracking: float = 0.0  # 1/1000 em
    caps: bool = False
    leading: float = 0.0   # px between baselines (0 = the font's own)
    bold: bool = False
    italic: bool = False
    point: bool = True     # point text (one line, from its anchor) or a paragraph box
    anchor: tuple[float, float] = (0.0, 0.0)  # point text: where its first baseline starts (px)
    box: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # paragraph text: its box (px)
    shown: tuple[int, int, int, int] = (0, 0, 0, 0)  # where its own picture goes (px)


@dataclass
class Layers:
    size: tuple[int, int]
    pieces: list[tuple[str, int]]          # ("slab", n) | ("spot", n) | ("text", n), bottom to top
    spots: list[Pocket]                    # as fractions (in layouts.psd_spots's order)
    spot_boxes: list[tuple[int, int, int, int]]  # px (may reach past the edges)
    slab_at: list[tuple[int, int]] = field(default_factory=list)  # where each slab's picture goes (px)
    texts: list[TextInfo] = field(default_factory=list)
    folder: str = ""                       # the cache folder with slab<n>.png, mask<n>.png, text<n>.png
    layered: bool = True                   # False: one flat picture, rectangular spots

    def slab(self, n: int) -> Image.Image:
        return _load(Path(self.folder) / f"slab{n}.png")

    def mask(self, n: int) -> Image.Image | None:
        p = Path(self.folder) / f"mask{n}.png"
        return _load(p) if p.exists() else None

    def text_picture(self, n: int) -> Image.Image | None:
        p = Path(self.folder) / f"text{n}.png"
        return _load(p) if p.exists() else None


def _load(path: Path) -> Image.Image:
    with Image.open(path) as im:
        im.load()
        return im.copy()


def cache_root() -> Path:
    from .settings import cache_dir

    return cache_dir() / "templates"


def _key(path: str) -> str:
    st = os.stat(path)
    return hashlib.sha1(f"{os.path.abspath(path)}|{st.st_size}|{st.st_mtime_ns}|{VERSION}".encode()).hexdigest()[:20]


def is_spot(name: str, kind: str, box: tuple[int, int, int, int], size: tuple[int, int]) -> bool:
    """layouts.psd_spots's rule: named with "photo", not text, not tiny."""
    w, h = box[2] - box[0], box[3] - box[1]
    return kind != "type" and "photo" in name.casefold() and w * h >= 0.005 * size[0] * size[1]


def read(path: str, spots: list[Pocket] | None = None, root: Path | None = None) -> Layers:
    """The template's pieces (from the cache when it has them). spots: the template's own (for a flat one)."""
    folder = (root or cache_root()) / _key(path)
    info = folder / "layers.json"
    if info.exists():
        try:
            return _from_json(json.loads(info.read_text(encoding="utf-8")), folder)
        except (OSError, ValueError, KeyError, TypeError):
            pass
    folder.mkdir(parents=True, exist_ok=True)
    layers = None
    if path.lower().endswith((".psd", ".psb")):
        try:
            layers = _read_psd(path, folder)
        except Exception:  # noqa: BLE001 - a PSD psd-tools can't read: shown flat, as Photoshop saved it
            layers = None
    if layers is None:
        layers = _flat(path, spots or [], folder)
    data = asdict(layers)
    data.pop("folder")
    info.write_text(json.dumps(data), encoding="utf-8")
    return layers


def _from_json(data: dict, folder: Path) -> Layers:
    return Layers(size=tuple(data["size"]), pieces=[tuple(p) for p in data["pieces"]],
                  spots=[Pocket(**s) for s in data["spots"]],
                  spot_boxes=[tuple(b) for b in data["spot_boxes"]],
                  slab_at=[tuple(a) for a in data["slab_at"]],
                  texts=[TextInfo(**{**t, "anchor": tuple(t["anchor"]), "box": tuple(t["box"]),
                                     "shown": tuple(t["shown"])}) for t in data["texts"]],
                  folder=str(folder), layered=data.get("layered", True))


def _flat(path: str, spots: list[Pocket], folder: Path) -> Layers:
    from photo_manager.core.thumbs import open_image

    picture = open_image(path).convert("RGBA")
    picture.save(folder / "slab0.png")
    w, h = picture.size
    boxes = [(round(s.x * w), round(s.y * h), round((s.x + s.w) * w), round((s.y + s.h) * h)) for s in spots]
    pieces = [("slab", 0)] + [("spot", n) for n in range(len(spots))]
    return Layers((w, h), pieces, list(spots), boxes, [(0, 0)], [], str(folder), layered=False)


def _read_psd(path: str, folder: Path) -> Layers:
    from psd_tools import PSDImage

    psd = PSDImage.open(path)
    size = (psd.width, psd.height)
    found: list[tuple[object, tuple[int, int, int, int]]] = []  # the spot layers
    order: list[tuple[str, object]] = []
    for layer in psd.descendants():
        if layer.is_group() or not layer.is_visible():
            continue
        box = tuple(int(v) for v in layer.bbox)
        if box[2] <= box[0] or box[3] <= box[1]:
            continue
        if is_spot(layer.name, layer.kind, box, size):
            order.append(("spot", layer))
            found.append((layer, box))
        elif layer.kind == "type" and _text_info(layer) is not None:
            order.append(("text", layer))
        else:
            order.append(("layer", layer))
    # Spots numbered as layouts.psd_spots numbers them (top to bottom, then left to right)
    w, h = size
    ranked = sorted(found, key=lambda f: (round(f[1][1] / h, 1), f[1][0] / w))
    number = {id(layer): n for n, (layer, _box) in enumerate(ranked)}
    spots, boxes = [], []
    for _layer, (x0, y0, x1, y1) in ranked:
        bw, bh = x1 - x0, y1 - y0
        ratio = bw / bh if bh else 1
        shape = "tall" if ratio < 0.92 else "wide" if ratio > 1.08 else "square"
        spots.append(Pocket(x0 / w, y0 / h, bw / w, bh / h, shape))
        boxes.append((x0, y0, x1, y1))

    def flatten(keep: list) -> tuple[Image.Image, tuple[int, int]]:
        """keep's layers flattened, transparent elsewhere; only round them (room for shadows): (picture, at)."""
        ids = {id(x) for x in keep}
        pad = max(w, h) // 20
        x0 = max(0, min(int(x.bbox[0]) for x in keep) - pad)
        y0 = max(0, min(int(x.bbox[1]) for x in keep) - pad)
        x1 = min(w, max(int(x.bbox[2]) for x in keep) + pad)
        y1 = min(h, max(int(x.bbox[3]) for x in keep) + pad)
        if x1 <= x0 or y1 <= y0:
            return Image.new("RGBA", (1, 1), (0, 0, 0, 0)), (0, 0)
        picture = psd.composite(viewport=(x0, y0, x1, y1), force=True,
                                layer_filter=lambda x: x.is_group() or id(x) in ids).convert("RGBA")
        return picture, (x0, y0)

    pieces: list[tuple[str, int]] = []
    texts: list[TextInfo] = []
    run: list = []
    slab_at: list[tuple[int, int]] = []

    def flush() -> None:
        if run:
            picture, (ax, ay) = flatten(run)
            bbox = picture.getbbox()
            if bbox is not None:  # (anything to see): only that part kept
                picture.crop(bbox).save(folder / f"slab{len(slab_at)}.png")
                pieces.append(("slab", len(slab_at)))
                slab_at.append((ax + bbox[0], ay + bbox[1]))
            run.clear()

    for what, layer in order:
        if what == "layer":
            run.append(layer)
        elif what == "spot":
            run.append(layer)  # the spot layer itself (its grey, its shadow) under the photo
            flush()
            n = number[id(layer)]
            x0, y0, _x1, _y1 = boxes[n]
            alpha = layer.topil()
            if alpha is not None:
                alpha = alpha.convert("RGBA").getchannel("A")
                alpha.save(folder / f"mask{n}.png")
            pieces.append(("spot", n))
        else:  # text
            flush()
            info = _text_info(layer)
            assert info is not None
            picture, (ax, ay) = flatten([layer])
            bbox = picture.getbbox()
            if bbox is not None:
                picture.crop(bbox).save(folder / f"text{len(texts)}.png")
                info.shown = (ax + bbox[0], ay + bbox[1], ax + bbox[2], ay + bbox[3])
            pieces.append(("text", len(texts)))
            texts.append(info)
    flush()
    return Layers(size, pieces, spots, boxes, slab_at, texts, str(folder))


_JUSTIFY = {0: "left", 1: "right", 2: "center", 3: "justify", 4: "justify", 5: "justify", 6: "justify"}


def _text_info(layer) -> TextInfo | None:  # type: ignore[no-untyped-def]
    """The text layer's text and its first style run (font, size, colour, tracking, caps, leading, alignment)."""
    try:
        engine, resources = layer.engine_dict, layer.resource_dict
        fonts = [str(f["Name"]).strip("'\"") for f in resources["FontSet"]]
        style = dict(resources["StyleSheetSet"][0]["StyleSheetData"])
        style.update(dict(engine["StyleRun"]["RunArray"][0]["StyleSheet"]["StyleSheetData"]))
        para = dict(resources.get("ParagraphSheetSet", [{}])[0].get("Properties", {}) or {})
        para.update(dict(engine["ParagraphRun"]["RunArray"][0]["ParagraphSheet"]["Properties"]))
        xx, _xy, _yx, yy, tx, ty = (float(v) for v in layer.transform)
        scale = abs(yy) or 1.0
        text = str(layer.text).replace("\r", "\n").rstrip("\n")
        if not text.strip():
            return None
        values = [float(v) for v in style.get("FillColor", {}).get("Values", [1, 0, 0, 0])]
        colour = "#" + "".join(f"{round(max(0.0, min(1.0, v)) * 255):02x}" for v in values[1:4])
        size = float(style.get("FontSize", 12.0)) * scale
        leading = 0.0 if style.get("AutoLeading", True) else float(style.get("Leading", 0.0)) * scale
        shape = engine["Rendered"]["Shapes"]["Children"][0]
        point = int(shape.get("ShapeType", 0)) == 0
        box = (0.0, 0.0, 0.0, 0.0)
        if not point:
            b = [float(v) for v in shape["Cookie"]["Photoshop"]["BoxBounds"]]
            box = (tx + b[0] * xx, ty + b[1] * yy, tx + b[2] * xx, ty + b[3] * yy)
        font = fonts[int(style.get("Font", 0))] if fonts else ""
        caps = int(style.get("FontCaps", 0)) == 2
        return TextInfo(text=text, font=font, size=size, colour=colour,
                        align=_JUSTIFY.get(int(para.get("Justification", 0)), "left"),
                        tracking=float(style.get("Tracking", 0)), caps=caps, leading=leading,
                        bold=bool(style.get("FauxBold", False)) or "bold" in font.lower(),
                        italic=bool(style.get("FauxItalic", False)) or bool(re.search("italic|oblique", font, re.I)),
                        point=point, anchor=(tx, ty), box=box)
    except Exception:  # noqa: BLE001 - text we can't read stays part of the picture
        return None
