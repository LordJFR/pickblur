"""Blurring helpers for pickblur."""
from __future__ import annotations

from typing import Iterable

import cv2
import numpy as np

from .detector import BoundingBox


def blur_region(
    image: np.ndarray,
    box: BoundingBox,
    strength: int = 35,
    feather: bool = True,
) -> np.ndarray:
    """Return a copy of ``image`` with the region defined by ``box`` blurred.

    Parameters
    ----------
    image:
        Source image (BGR, as loaded by OpenCV).
    box:
        Bounding box ``(x, y, w, h)`` to blur, in pixel coordinates.
    strength:
        Controls how heavily the region is blurred; higher values blur
        more aggressively, all the way up to a fully solid (flat average
        color) patch at very high values. Internally forced to be a
        positive odd integer and used as a Gaussian kernel size, up to a
        point -- see implementation note below.
    feather:
        If True, blends the blurred region into the original image using
        an elliptical, softened mask so the blur doesn't have a harsh
        rectangular edge. If False, the whole box is hard-blurred.

    Implementation note
    --------------------
    ``cv2.GaussianBlur`` empirically plateaus once its kernel size grows
    much larger than the region being blurred (an artifact of how OpenCV
    handles border reflection for very large kernels): beyond a certain
    point, an even bigger kernel stops making the result any blurrier, so
    a face could remain partially recognizable no matter how high
    ``strength`` was set. To keep ``strength`` meaningfully increasing
    all the way to "fully obscured", the Gaussian kernel is capped at a
    size proportional to the region, and any additional requested
    strength beyond that is applied by blending further toward a flat
    fill of the region's own average color.
    """
    x, y, w, h = box
    x, y = max(int(x), 0), max(int(y), 0)
    x2 = min(x + int(w), image.shape[1])
    y2 = min(y + int(h), image.shape[0])
    if x2 <= x or y2 <= y:
        return image

    result = image.copy()
    roi = result[y:y2, x:x2]
    roi_h, roi_w = roi.shape[:2]

    k = max(3, int(strength) | 1)  # force odd, at least 3

    # Beyond this kernel size, more blur radius no longer meaningfully
    # increases blur (see docstring above) -- so cap it here.
    gaussian_cap = max(3, (max(roi_h, roi_w) * 2) | 1)
    gaussian_k = min(k, gaussian_cap)
    blurred_roi = cv2.GaussianBlur(roi, (gaussian_k, gaussian_k), 0)

    if k > gaussian_cap:
        # Requested strength exceeds what a Gaussian kernel alone can
        # usefully deliver on a region this size: keep increasing
        # "blurriness" by blending toward the region's flat average
        # color, reaching a fully solid patch once strength is about
        # double the cap.
        excess = min(1.0, (k - gaussian_cap) / gaussian_cap)
        mean_color = roi.reshape(-1, roi.shape[-1]).mean(axis=0)
        flat_fill = np.empty_like(roi, dtype=np.float32)
        flat_fill[:] = mean_color
        blurred_roi = (
            blurred_roi.astype(np.float32) * (1 - excess) + flat_fill * excess
        ).astype(np.uint8)

    if not feather:
        result[y:y2, x:x2] = blurred_roi
        return result

    # The feather (soft edge) kernel is intentionally independent of the
    # content-blur kernel above: it should stay proportional to the
    # region's own size so the edge falloff looks reasonable at any
    # `strength`, rather than itself hitting the same large-kernel
    # plateau and washing out into a near-uniform mask.
    feather_k = max(3, (min(roi_h, roi_w) // 4) | 1)
    mask = np.zeros(roi.shape[:2], dtype=np.uint8)
    center = (roi_w // 2, roi_h // 2)
    axes = (max(1, roi_w // 2), max(1, roi_h // 2))
    cv2.ellipse(mask, center, axes, 0, 0, 360, 255, -1)
    mask = cv2.GaussianBlur(mask, (feather_k, feather_k), 0)
    mask_f = (mask.astype(np.float32) / 255.0)[..., None]

    blended = (
        roi.astype(np.float32) * (1 - mask_f)
        + blurred_roi.astype(np.float32) * mask_f
    )
    result[y:y2, x:x2] = blended.astype(np.uint8)
    return result


def blur_selected_faces(
    image: np.ndarray,
    boxes: Iterable[BoundingBox],
    strength: int = 35,
) -> np.ndarray:
    """Apply :func:`blur_region` for every box in ``boxes``.

    Returns a new image; ``image`` itself is not modified.
    """
    result = image.copy()
    for box in boxes:
        result = blur_region(result, box, strength=strength)
    return result
