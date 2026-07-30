"""Face detection for the pickblur Android app.

Vendored (not imported) from pickblur's own src/pickblur/detector.py.
Why vendored rather than depending on the `pickblur` PyPI package
directly: pickblur's pyproject.toml depends on the desktop
`opencv-python` wheel, which has no Android build. Android instead needs
OpenCV cross-compiled via python-for-android's own "opencv" recipe
(configured in buildozer.spec). The actual Python code that calls cv2 is
identical either way -- only the cascade file lookup differs slightly,
since this app doesn't have pickblur's installed package layout to use
importlib.resources against.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import cv2
import numpy as np

BoundingBox = Tuple[int, int, int, int]

_HERE = os.path.dirname(os.path.abspath(__file__))
_DEFAULT_CASCADE_PATH = os.path.join(_HERE, "data", "haarcascade_frontalface_default.xml")


@dataclass
class FaceDetector:
    """Detects faces in an image using a Haar Cascade classifier."""

    cascade_path: str = _DEFAULT_CASCADE_PATH
    scale_factor: float = 1.1
    min_neighbors: int = 5
    min_size: Tuple[int, int] = field(default=(30, 30))

    def __post_init__(self) -> None:
        if not os.path.isfile(self.cascade_path):
            raise FileNotFoundError(
                f"Could not locate cascade file at {self.cascade_path!r}. "
                "Make sure data/haarcascade_frontalface_default.xml is "
                "bundled alongside this module (see buildozer.spec's "
                "source.include_exts / source.include_patterns)."
            )
        self._classifier = cv2.CascadeClassifier(self.cascade_path)
        if self._classifier.empty():
            raise RuntimeError(f"Failed to load cascade classifier from {self.cascade_path}")

    def detect(self, image_bgr: np.ndarray) -> List[BoundingBox]:
        if image_bgr is None or image_bgr.size == 0:
            return []

        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)

        detections = self._classifier.detectMultiScale(
            gray,
            scaleFactor=self.scale_factor,
            minNeighbors=self.min_neighbors,
            minSize=self.min_size,
        )

        boxes = [tuple(int(v) for v in box) for box in detections]
        boxes.sort(key=lambda b: b[0])
        return boxes
