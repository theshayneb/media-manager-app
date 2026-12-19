"""Finding faces and their "fingerprints" (no Qt): OpenCV's YuNet face detector and SFace face recognizer
(opencv_zoo models, bundled in faces/ next to the app, or vendor/faces when run from the source)."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

DETECTOR = "face_detection_yunet_2023mar.onnx"
RECOGNIZER = "face_recognition_sface_2021dec.onnx"
MAX_SIDE = 1280      # photos are looked at this big (faces smaller than ~40 px then aren't used)
MIN_FACE = 40        # px, at that size
MIN_SCORE = 0.85     # how sure the detector must be that it's a face
DRAWN_SCORE = 0.5    # inside a box the user drew ("Show me"): less sure will do


@dataclass
class Face:
    box: tuple[float, float, float, float]  # x, y, w, h as fractions of the (upright) photo
    score: float
    embedding: bytes  # 128 float32, normalised


def model_dir() -> Path | None:
    candidates = []
    if getattr(sys, "frozen", False):
        candidates.append(Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "faces")
    candidates.append(Path(__file__).resolve().parents[2] / "vendor" / "faces")
    for c in candidates:
        if (c / DETECTOR).exists() and (c / RECOGNIZER).exists():
            return c
    return None


def available() -> bool:
    try:
        import cv2  # noqa: F401
    except ImportError:
        return False
    return model_dir() is not None


class Engine:
    """One per thread (OpenCV's models aren't shared between threads)."""

    def __init__(self) -> None:
        import cv2

        folder = model_dir()
        if folder is None:
            raise FileNotFoundError("The face models aren't installed")
        self.cv2 = cv2
        self.detector = cv2.FaceDetectorYN.create(str(folder / DETECTOR), "", (320, 320), MIN_SCORE, 0.3, 5000)
        self.recognizer = cv2.FaceRecognizerSF.create(str(folder / RECOGNIZER), "")

    def faces(self, path: str) -> list[Face]:
        """The faces in a photo (upright as it's shown)."""
        bgr = self._load(path)
        h, w = bgr.shape[:2]
        out = []
        for row in self._detect(bgr):
            x, y, fw, fh, score = float(row[0]), float(row[1]), float(row[2]), float(row[3]), float(row[14])
            if min(fw, fh) < MIN_FACE or score < MIN_SCORE:
                continue
            out.append(Face((max(0.0, x / w), max(0.0, y / h), fw / w, fh / h), score, self._feature(bgr, row)))
        return out

    def face_at(self, path: str, box: tuple[float, float, float, float]) -> Face:
        """The face in a box the user drew ("Show me": a face that wasn't found by itself). Looked for again inside
        it, bigger and less strictly; if still not found, the box itself is used as the face."""
        import numpy as np

        bgr = self._load(path)
        h, w = bgr.shape[:2]
        bx, by, bw, bh = box[0] * w, box[1] * h, max(2.0, box[2] * w), max(2.0, box[3] * h)
        # the box and some room around it, looked at at least 320 px big
        left, top = int(max(0, bx - bw * 0.5)), int(max(0, by - bh * 0.5))
        right, bottom = int(min(w, bx + bw * 1.5)), int(min(h, by + bh * 1.5))
        part = bgr[top:bottom, left:right]
        zoom = max(1.0, 320 / max(1, min(part.shape[:2])))
        if zoom > 1:
            part = self.cv2.resize(part, (round(part.shape[1] * zoom), round(part.shape[0] * zoom)))
        cx, cy = (bx + bw / 2 - left) * zoom, (by + bh / 2 - top) * zoom
        best = None
        for row in self._detect(part, DRAWN_SCORE):
            fx, fy, fw, fh = (float(v) for v in row[:4])
            if fx <= cx <= fx + fw and fy <= cy <= fy + fh:
                d = (fx + fw / 2 - cx) ** 2 + (fy + fh / 2 - cy) ** 2
                if best is None or d < best[0]:
                    best = (d, row)
        if best is not None:
            row = best[1]
            fx, fy, fw, fh = (float(v) for v in row[:4])
            found = ((left + fx / zoom) / w, (top + fy / zoom) / h, fw / zoom / w, fh / zoom / h)
            return Face(found, float(row[14]), self._feature(part, row))
        face = bgr[int(by):int(by + bh), int(bx):int(bx + bw)]
        face = self.cv2.resize(face, (112, 112))
        feature = self.recognizer.feature(np.ascontiguousarray(face)).astype("float32").flatten()
        feature /= max(1e-6, float(np.linalg.norm(feature)))
        return Face(box, 0.0, feature.tobytes())

    def _load(self, path: str):  # type: ignore[no-untyped-def]
        """The photo upright, at most MAX_SIDE, as OpenCV's BGR."""
        import numpy as np
        from PIL import Image, ImageOps

        from photo_manager.core import thumbs  # noqa: F401  (HEIC opener)

        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im)
            im.draft("RGB", (MAX_SIDE, MAX_SIDE))
            im = im.convert("RGB")
            scale = min(1.0, MAX_SIDE / max(im.size))
            if scale < 1:
                im = im.resize((round(im.width * scale), round(im.height * scale)))
            return np.ascontiguousarray(np.asarray(im)[:, :, ::-1])

    def _detect(self, bgr, threshold: float = MIN_SCORE) -> list:  # type: ignore[no-untyped-def,type-arg]
        h, w = bgr.shape[:2]
        self.detector.setInputSize((w, h))
        self.detector.setScoreThreshold(threshold)
        try:
            _ok, found = self.detector.detect(bgr)
        finally:
            self.detector.setScoreThreshold(MIN_SCORE)
        return list(found) if found is not None else []

    def _feature(self, bgr, row) -> bytes:  # type: ignore[no-untyped-def]
        import numpy as np

        aligned = self.recognizer.alignCrop(bgr, row)
        feature = self.recognizer.feature(aligned).astype("float32").flatten()
        feature /= max(1e-6, float(np.linalg.norm(feature)))
        return feature.tobytes()


def online_only(path: str) -> bool:
    """A OneDrive file that isn't on this PC (only in the cloud): reading it would download it."""
    if os.name != "nt":
        return False
    try:
        attrs = os.stat(path).st_file_attributes  # type: ignore[attr-defined]
    except OSError:
        return False
    return bool(attrs & (0x400000 | 0x40000 | 0x1000))  # RECALL_ON_DATA_ACCESS, RECALL_ON_OPEN, OFFLINE
