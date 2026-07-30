"""Face detection utilities for pickblur.

This module wraps a Haar Cascade classifier so the rest of the package
doesn't need to know which detection backend is in use. The cascade XML
is bundled *inside pickblur's own package data* (see ``pickblur/data/``)
rather than relying on the installed OpenCV wheel to ship it -- different
opencv-python builds and versions have not always reliably included the
``cv2.data.haarcascades`` directory, so shipping our own copy keeps
``pip install pickblur`` a genuine one-step install regardless of that.
If, on your system, OpenCV *does* provide its own cascades and you'd
rather use those (or a different cascade, e.g. profile-face detection),
you can still point ``cascade_path`` at any cascade file you like.

Swapping in a more accurate backend later (a DNN model, MediaPipe,
InsightFace, etc.) only requires changing this file.
"""
from __future__ import annotations

import importlib.resources
import os
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import cv2
import numpy as np

BoundingBox = Tuple[int, int, int, int]  # x, y, w, h in pixel coordinates

_DEFAULT_CASCADE_FILENAME = "haarcascade_frontalface_default.xml"


def _bundled_cascade_path(filename: str) -> Optional[str]:
    """Return the path to a cascade file bundled in ``pickblur/data``."""
    try:
        resource = importlib.resources.files("pickblur.data").joinpath(filename)
        if resource.is_file():
            return str(resource)
    except (ModuleNotFoundError, FileNotFoundError, TypeError):
        pass
    return None


def _opencv_cascade_path(filename: str) -> Optional[str]:
    """Return the path to a cascade file bundled with the OpenCV wheel."""
    candidate = os.path.join(cv2.data.haarcascades, filename)
    return candidate if os.path.isfile(candidate) else None


@dataclass
class FaceDetector:
    """Detects faces in an image using a Haar Cascade classifier.

    Parameters
    ----------
    cascade_name:
        Name of the cascade XML file to use. Resolved first against
        pickblur's bundled data, then against OpenCV's own data
        directory, unless ``cascade_path`` is given explicitly.
    cascade_path:
        Explicit path to a cascade XML file, bypassing the lookup above.
        Use this to supply your own/custom cascade.
    scale_factor:
        How much the image size is reduced at each image scale.
    min_neighbors:
        How many neighbors each candidate rectangle should retain.
    min_size:
        Minimum possible face size (width, height) in pixels. Faces
        smaller than this are ignored.
    """

    cascade_name: str = _DEFAULT_CASCADE_FILENAME
    cascade_path: Optional[str] = None
    scale_factor: float = 1.1
    min_neighbors: int = 5
    min_size: Tuple[int, int] = field(default=(30, 30))

    def __post_init__(self) -> None:
        resolved_path = (
            self.cascade_path
            or _bundled_cascade_path(self.cascade_name)
            or _opencv_cascade_path(self.cascade_name)
        )
        if resolved_path is None:
            raise FileNotFoundError(
                f"Could not locate cascade file {self.cascade_name!r} in "
                "pickblur's bundled data or in the installed OpenCV "
                "package. Try reinstalling pickblur, or pass an explicit "
                "cascade_path=... pointing at a valid Haar cascade XML file."
            )
        self._classifier = cv2.CascadeClassifier(resolved_path)
        if self._classifier.empty():
            raise RuntimeError(f"Failed to load cascade classifier from {resolved_path}")

    def detect(self, image_bgr: np.ndarray) -> List[BoundingBox]:
        """Detect faces in a BGR image (as loaded by ``cv2.imread``).

        Returns a list of bounding boxes ``(x, y, w, h)`` in pixel
        coordinates, sorted left-to-right so that box order is stable
        and predictable across runs.
        """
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
