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
            bgr = np.ascontiguousarray(np.asarray(im)[:, :, ::-1])
        h, w = bgr.shape[:2]
        self.detector.setInputSize((w, h))
        _ok, found = self.detector.detect(bgr)
        out = []
        for row in (found if found is not None else []):
            x, y, fw, fh, score = float(row[0]), float(row[1]), float(row[2]), float(row[3]), float(row[14])
            if min(fw, fh) < MIN_FACE or score < MIN_SCORE:
                continue
            aligned = self.recognizer.alignCrop(bgr, row)
            feature = self.recognizer.feature(aligned).astype("float32").flatten()
            feature /= max(1e-6, float(np.linalg.norm(feature)))
            out.append(Face((max(0.0, x / w), max(0.0, y / h), fw / w, fh / h), score, feature.tobytes()))
        return out


def online_only(path: str) -> bool:
    """A OneDrive file that isn't on this PC (only in the cloud): reading it would download it."""
    if os.name != "nt":
        return False
    try:
        attrs = os.stat(path).st_file_attributes  # type: ignore[attr-defined]
    except OSError:
        return False
    return bool(attrs & (0x400000 | 0x40000 | 0x1000))  # RECALL_ON_DATA_ACCESS, RECALL_ON_OPEN, OFFLINE
