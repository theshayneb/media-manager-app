"""Blur background (the user's request, approved mock-up, 0.7.76): the subject is found by U²-Net (u2netp, Apache 2.0,
a small salient-object model: things in front, not only people — the user's photos are mostly objects and crafts),
run by OpenCV's DNN (no new dependency); the user paints Keep sharp / Blur over its mistakes. No Qt.

Strokes are kept as fractions of the photo as it is (upright, not turned), so the same edit is replayed on the
screen-sized picture and on the full-size file; the subject is found again on each (the model sees the photo at
320 × 320 either way, so both get the same subject)."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

MODEL = "u2netp.onnx"
SIDE = 320  # what the model looks at
MEAN, STD = np.array([0.485, 0.456, 0.406], np.float32), np.array([0.229, 0.224, 0.225], np.float32)
STRENGTH = 50  # the Strength slider when Blur is first opened
EDGES = 25  # the Edges slider: how gently the subject fades into the blur (0 crisp .. 100 soft; the user's request)


@dataclass
class Stroke:
    keep: bool                      # Keep sharp (True) or Blur (False)
    radius: float                   # a fraction of the photo's longer side
    points: list[tuple[float, float]] = field(default_factory=list)  # fractions of the upright photo


@dataclass
class Blur:
    strength: int = 0               # 0 = none .. 100
    strokes: list[Stroke] = field(default_factory=list)
    edges: int = EDGES              # 0 = crisp .. 100 = soft

    def unchanged(self) -> bool:
        return self.strength <= 0


def model_path() -> Path | None:
    """Bundled with People's models (faces/ next to the app, or vendor/faces from the source)."""
    candidates = []
    if getattr(sys, "frozen", False):
        candidates.append(Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "faces" / MODEL)
    candidates.append(Path(__file__).resolve().parents[1] / "vendor" / "faces" / MODEL)
    return next((c for c in candidates if c.exists()), None)


_NET = None


def _net():  # type: ignore[no-untyped-def]
    global _NET
    if _NET is None:
        import cv2

        path = model_path()
        if path is None:
            raise OSError("The subject finder (u2netp.onnx) isn't installed")
        _NET = cv2.dnn.readNetFromONNX(str(path))
    return _NET


def find_subject(image: Image.Image) -> np.ndarray:
    """How much each pixel is the subject (0..1), the image's size."""
    import cv2

    rgb = np.asarray(image.convert("RGB").resize((SIDE, SIDE), Image.Resampling.BILINEAR), np.float32) / 255
    blob = ((rgb - MEAN) / STD).transpose(2, 0, 1)[None].astype(np.float32)
    net = _net()
    net.setInput(blob)
    out = net.forward()[0, 0]
    low, high = float(out.min()), float(out.max())
    out = (out - low) / (high - low) if high - low > 1e-6 else np.zeros_like(out)
    return cv2.resize(out.astype(np.float32), image.size, interpolation=cv2.INTER_LINEAR)


def edge_sigma(longer: int, edges: int) -> float:
    """How far the sharp/blurred border is softened, in pixels (Edges 0: 0.1% of the longer side .. 100: 1.6%)."""
    return max(0.5, longer * (0.001 + edges / 100 * 0.015))


def mask(size: tuple[int, int], subject: np.ndarray, strokes: list[Stroke], edges: int = EDGES) -> np.ndarray:
    """The subject with the user's strokes painted over it (1 = sharp), its edge softened (Edges)."""
    import cv2

    w, h = size
    m = subject.copy() if subject.shape == (h, w) else cv2.resize(subject, (w, h))
    longer = max(w, h)
    for s in strokes:
        value = 1.0 if s.keep else 0.0
        thick = max(1, round(s.radius * longer * 2))
        pts = [(round(x * w), round(y * h)) for x, y in s.points]
        for a, b in zip(pts, pts[1:], strict=False):
            cv2.line(m, a, b, value, thick, cv2.LINE_AA)
        if pts:
            cv2.circle(m, pts[0], thick // 2, value, -1, cv2.LINE_AA)
            cv2.circle(m, pts[-1], thick // 2, value, -1, cv2.LINE_AA)
    return np.clip(cv2.GaussianBlur(np.clip(m, 0, 1), (0, 0), edge_sigma(longer, edges)), 0, 1)


def apply_blur(image: Image.Image, blur: Blur | None, subject: np.ndarray | None = None) -> Image.Image:
    """The background blurred (subject: found already, for the screen; else found now). Only the background's own
    colours are blurred, so the subject doesn't bleed into it."""
    if blur is None or blur.unchanged():
        return image
    import cv2

    alpha = image.getchannel("A") if image.mode == "RGBA" else None
    arr = np.asarray(image.convert("RGB"), np.float32)
    h, w = arr.shape[:2]
    m = mask((w, h), find_subject(image) if subject is None else subject, blur.strokes, blur.edges)[:, :, None]
    sigma = max(0.5, blur.strength / 100 * 0.025 * max(w, h))
    back = 1 - m
    # A strong blur is smooth: done on a copy shrunk so the blur is ~4 px there, then enlarged (a 12 MP photo took
    # 25 s at full size; this is under a second, and looks the same).
    k = max(1.0, sigma / 4)
    small = (max(1, round(w / k)), max(1, round(h / k)))

    def soft(a: np.ndarray) -> np.ndarray:
        if k > 1:
            a = cv2.resize(a, small, interpolation=cv2.INTER_AREA)
        a = cv2.GaussianBlur(a, (0, 0), sigma / k)
        return cv2.resize(a, (w, h), interpolation=cv2.INTER_LINEAR) if k > 1 else a

    spread = soft(arr * back)
    weight = soft(np.ascontiguousarray(back[:, :, 0]))[:, :, None]
    blurred = np.where(weight > 1e-3, spread / np.maximum(weight, 1e-3), soft(arr))
    out = Image.fromarray(np.clip(arr * m + blurred * back, 0, 255).astype(np.uint8), "RGB")
    if alpha is not None:
        out.putalpha(alpha)
    return out


def upright_point(fx: float, fy: float, quarter: int, mirror: bool) -> tuple[float, float]:
    """A point on the photo as shown (turned: mirrored, then quarter × 90° clockwise) → on the photo as it is."""
    for _ in range(quarter % 4):  # undo each 90° clockwise turn
        fx, fy = fy, 1 - fx
    if mirror:
        fx = 1 - fx
    return fx, fy
