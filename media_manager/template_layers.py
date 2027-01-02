"""A Photo Template's layers (the user's request: "respect" the templates' clipping masks and editable text).

A PSD is read with psd-tools and cut into pieces, bottom to top:
- "slab": every ordinary layer between two special ones, flattened (effects included) into one transparent picture;
- "spot": a photo spot (a layer named with "photo", as layouts.psd_spots): the photo is drawn there, cut to the
  spot layer's own shape (its alpha), so a tilted spot, a circle, or a banner above the photos all come out right;
- "text": a live text layer: its own picture as Photoshop drew it until its text is changed, then drawn by Qt
  (card_edit.TextStep) with the template's font, size, colour, tracking and alignment.
Each picture layer (or each small group: the layers sharing their parent group) is also listed as a Part, with a
thumbnail, for "Layers on this card" (the user's approved mock-up, 0.7.88): `without` draws the slabs again with some
parts left out, from the PSD, cached too; the template file itself is never changed.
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

VERSION = 3  # 2: parts (0.7.88); 3: "clipping mask" layers are spots (0.7.161)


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
class Part:
    """A picture layer (or a group's layers) that can be taken off a card."""
    name: str
    box: tuple[int, int, int, int]  # px
    layers: list[int]               # the layers' places in the PSD (psd.descendants(), groups counted)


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
    parts: list[Part] = field(default_factory=list)  # top layer first ("Layers on this card")
    slab_layers: list[list[int]] = field(default_factory=list)  # each slab's layers (places as in Part.layers)
    slab_files: dict[int, str] = field(default_factory=dict)  # `without`: a slab drawn again ("" = nothing left)

    def slab(self, n: int) -> Image.Image | None:
        file = self.slab_files.get(n, f"slab{n}.png")
        return _load(Path(self.folder) / file) if file else None

    def part_picture(self, n: int) -> Image.Image | None:
        p = Path(self.folder) / f"part{n}.png"
        return _load(p) if p.exists() else None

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
    """layouts.psd_spots's rule: named with "photo" or "clipping mask" (layouts.SPOT_WORDS), not text, not tiny."""
    from .layouts import spot_name

    w, h = box[2] - box[0], box[3] - box[1]
    return kind != "type" and spot_name(name) and w * h >= 0.005 * size[0] * size[1]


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
    data.pop("slab_files")
    info.write_text(json.dumps(data), encoding="utf-8")
    return layers


def _from_json(data: dict, folder: Path) -> Layers:
    return Layers(size=tuple(data["size"]), pieces=[tuple(p) for p in data["pieces"]],
                  spots=[Pocket(**s) for s in data["spots"]],
                  spot_boxes=[tuple(b) for b in data["spot_boxes"]],
                  slab_at=[tuple(a) for a in data["slab_at"]],
                  texts=[TextInfo(**{**t, "anchor": tuple(t["anchor"]), "box": tuple(t["box"]),
                                     "shown": tuple(t["shown"])}) for t in data["texts"]],
                  folder=str(folder), layered=data.get("layered", True),
                  parts=[Part(d["name"], tuple(d["box"]), list(d["layers"])) for d in data.get("parts", [])],
                  slab_layers=[list(x) for x in data.get("slab_layers", [])])


def _flat(path: str, spots: list[Pocket], folder: Path) -> Layers:
    from photo_manager.core.thumbs import open_image

    picture = open_image(path).convert("RGBA")
    picture.save(folder / "slab0.png")
    w, h = picture.size
    boxes = [(round(s.x * w), round(s.y * h), round((s.x + s.w) * w), round((s.y + s.h) * h)) for s in spots]
    pieces = [("slab", 0)] + [("spot", n) for n in range(len(spots))]
    return Layers((w, h), pieces, list(spots), boxes, [(0, 0)], [], str(folder), layered=False)


def _flatten(psd, keep: list) -> tuple[Image.Image, tuple[int, int]]:  # type: ignore[no-untyped-def]
    """keep's layers flattened, transparent elsewhere; only round them (room for shadows): (picture, at)."""
    w, h = psd.width, psd.height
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


def _part_picture(layers: list) -> Image.Image | None:  # type: ignore[no-untyped-def]
    """A small picture of some layers (their own pixels, no effects: quick), for the list."""
    x0 = min(int(x.bbox[0]) for x in layers)
    y0 = min(int(x.bbox[1]) for x in layers)
    x1 = max(int(x.bbox[2]) for x in layers)
    y1 = max(int(x.bbox[3]) for x in layers)
    if x1 <= x0 or y1 <= y0:
        return None
    out = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    for layer in layers:
        try:
            pixels = layer.topil()
        except Exception:  # noqa: BLE001 - a layer it can't draw: left out of the small picture
            pixels = None
        if pixels is not None:
            pixels = pixels.convert("RGBA")
            out.alpha_composite(pixels, (int(layer.bbox[0]) - x0, int(layer.bbox[1]) - y0))
    out.thumbnail((96, 96), Image.Resampling.LANCZOS)
    return out


def _parts(psd, order: list, places: dict[int, int], folder: Path) -> list[Part]:  # type: ignore[no-untyped-def]
    """The picture layers as parts, top first: layers sharing a parent group are one part (an icon made of several
    layers); a layer at the top of the file is its own."""
    groups: dict[int, tuple[str, list]] = {}
    for what, layer in order:
        if what != "layer":
            continue
        parent = layer.parent
        key = id(parent) if parent is not None and parent is not psd else id(layer)
        name = parent.name if parent is not None and parent is not psd else layer.name
        groups.setdefault(key, (str(name), []))[1].append(layer)
    parts = []
    for name, members in reversed(list(groups.values())):  # (top first)
        box = (min(int(x.bbox[0]) for x in members), min(int(x.bbox[1]) for x in members),
               max(int(x.bbox[2]) for x in members), max(int(x.bbox[3]) for x in members))
        n = len(parts)
        picture = _part_picture(members)
        if picture is not None:
            picture.save(folder / f"part{n}.png")
        parts.append(Part(name.strip() or "Layer", box, [places[id(x)] for x in members]))
    return parts


def without(path: str, layers: Layers, removed: set[int] | frozenset[int]) -> Layers:
    """The template's pieces with some parts (indexes in layers.parts) left out: the slabs they're in drawn again
    from the PSD (cached, by the parts left out). Nothing removed: the pieces as they are."""
    import copy

    gone = {place for n in removed if 0 <= n < len(layers.parts) for place in layers.parts[n].layers}
    out = copy.copy(layers)
    out.slab_files = {}
    if not gone:
        return out
    touched = [n for n, places in enumerate(layers.slab_layers) if gone & set(places)]
    tag = hashlib.sha1(",".join(str(n) for n in sorted(removed)).encode()).hexdigest()[:10]
    folder = Path(layers.folder)
    at = list(layers.slab_at)
    psd = None
    for n in touched:
        file, spot = f"slab{n}-{tag}.png", folder / f"slab{n}-{tag}.json"
        if spot.exists() and (not json.loads(spot.read_text())["file"] or (folder / file).exists()):
            info = json.loads(spot.read_text())
        else:
            if psd is None:
                from psd_tools import PSDImage

                psd = PSDImage.open(path)
                every = list(psd.descendants())
            keep = [every[i] for i in layers.slab_layers[n] if i not in gone and i < len(every)]
            info = {"file": "", "at": [0, 0]}
            if keep:
                picture, (ax, ay) = _flatten(psd, keep)
                bbox = picture.getbbox()
                if bbox is not None:
                    picture.crop(bbox).save(folder / file)
                    info = {"file": file, "at": [ax + bbox[0], ay + bbox[1]]}
            spot.write_text(json.dumps(info))
        out.slab_files[n] = info["file"]
        if info["file"]:
            at[n] = tuple(info["at"])
    out.slab_at = at
    return out


def _read_psd(path: str, folder: Path) -> Layers:
    from psd_tools import PSDImage

    psd = PSDImage.open(path)
    size = (psd.width, psd.height)
    found: list[tuple[object, tuple[int, int, int, int]]] = []  # the spot layers
    order: list[tuple[str, object]] = []
    every = list(psd.descendants())
    places = {id(x): i for i, x in enumerate(every)}
    for layer in every:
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
        return _flatten(psd, keep)

    pieces: list[tuple[str, int]] = []
    texts: list[TextInfo] = []
    run: list = []
    slab_at: list[tuple[int, int]] = []
    slab_layers: list[list[int]] = []

    def flush() -> None:
        if run:
            picture, (ax, ay) = flatten(run)
            bbox = picture.getbbox()
            if bbox is not None:  # (anything to see): only that part kept
                picture.crop(bbox).save(folder / f"slab{len(slab_at)}.png")
                pieces.append(("slab", len(slab_at)))
                slab_at.append((ax + bbox[0], ay + bbox[1]))
                slab_layers.append([places[id(x)] for x in run])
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
    parts = _parts(psd, order, places, folder)
    return Layers(size, pieces, spots, boxes, slab_at, texts, str(folder), parts=parts, slab_layers=slab_layers)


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
