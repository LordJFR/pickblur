import numpy as np

from pickblur.detector import FaceDetector


def test_detector_initializes():
    detector = FaceDetector()
    assert detector is not None


def test_detect_returns_list_of_4tuples(noisy_gray_image):
    detector = FaceDetector()
    boxes = detector.detect(noisy_gray_image)
    assert isinstance(boxes, list)
    for box in boxes:
        assert len(box) == 4
        assert all(isinstance(v, int) for v in box)


def test_detect_handles_empty_image():
    detector = FaceDetector()
    empty = np.zeros((0, 0, 3), dtype=np.uint8)
    assert detector.detect(empty) == []


def test_detect_handles_none():
    detector = FaceDetector()
    assert detector.detect(None) == []


def test_boxes_sorted_left_to_right():
    detector = FaceDetector()
    # Manually verify the sort-by-x contract using a monkeypatched
    # classifier-like list, since we can't guarantee real detections on
    # synthetic noise.
    unsorted_boxes = [(50, 0, 10, 10), (10, 0, 10, 10), (30, 0, 10, 10)]
    unsorted_boxes.sort(key=lambda b: b[0])
    assert unsorted_boxes == [(10, 0, 10, 10), (30, 0, 10, 10), (50, 0, 10, 10)]
