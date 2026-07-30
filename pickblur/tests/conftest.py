import numpy as np
import pytest


@pytest.fixture
def solid_color_image():
    """A simple 200x200 solid-color BGR image, useful for blur tests
    where actual face content doesn't matter."""
    img = np.full((200, 200, 3), 120, dtype=np.uint8)
    return img


@pytest.fixture
def noisy_gray_image():
    """A synthetic grayscale-like noisy image; not expected to trigger
    face detections, but useful for smoke-testing that detection code
    runs without crashing on arbitrary input."""
    rng = np.random.default_rng(42)
    img = rng.integers(0, 255, size=(300, 300, 3), dtype=np.uint8)
    return img
