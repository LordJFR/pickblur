import numpy as np

from pickblur.blur_utils import blur_region, blur_selected_faces


def test_blur_region_changes_pixels(solid_color_image):
    # Use a non-solid patch so blurring actually changes something:
    # inject a sharp checkerboard so Gaussian blur has visible effect.
    img = solid_color_image.copy()
    img[40:60, 40:60] = 0  # a dark square within the box we'll blur
    box = (20, 20, 60, 60)

    blurred = blur_region(img, box, strength=15, feather=False)
    region_before = img[20:80, 20:80]
    region_after = blurred[20:80, 20:80]

    assert not np.array_equal(region_before, region_after)
    assert blurred.shape == img.shape


def test_blur_region_out_of_bounds_box_is_noop(solid_color_image):
    # A box entirely outside the image should not raise, and should
    # return an image equal to the input.
    box = (500, 500, 50, 50)
    result = blur_region(solid_color_image, box)
    assert np.array_equal(result, solid_color_image)


def test_blur_region_partial_out_of_bounds_clips(solid_color_image):
    h, w = solid_color_image.shape[:2]
    box = (w - 10, h - 10, 50, 50)  # extends past the edge
    result = blur_region(solid_color_image, box, feather=False)
    assert result.shape == solid_color_image.shape


def test_blur_selected_faces_applies_all_boxes(solid_color_image):
    img = solid_color_image.copy()
    img[10:30, 10:30] = 0
    img[100:120, 100:120] = 255

    boxes = [(0, 0, 40, 40), (90, 90, 40, 40)]
    result = blur_selected_faces(img, boxes, strength=11)

    assert result.shape == img.shape
    assert not np.array_equal(result, img)


def test_blur_does_not_mutate_input(solid_color_image):
    img = solid_color_image.copy()
    original = img.copy()
    _ = blur_region(img, (10, 10, 30, 30))
    assert np.array_equal(img, original)


def test_high_strength_fully_obscures_detail():
    # Regression test: cv2.GaussianBlur alone plateaus once its kernel is
    # much larger than the region (an OpenCV border-handling quirk), so a
    # naive implementation stops getting any blurrier past a certain
    # strength -- a face could stay partially visible even at strength=500+.
    # blur_region must keep increasing "unrecognizability" via a flat
    # average-color blend once the Gaussian kernel plateaus, converging to
    # a perfectly flat (zero spatial variance) patch at high strength.
    rng = np.random.default_rng(7)
    img = rng.integers(0, 255, size=(200, 200, 3), dtype=np.uint8)
    box = (20, 20, 160, 160)

    def spatial_std(arr):
        arr = arr.astype(np.float64)
        per_channel_mean = arr.reshape(-1, arr.shape[-1]).mean(axis=0)
        return (arr - per_channel_mean).std()

    x, y, w, h = box
    original_std = spatial_std(img[y : y + h, x : x + w])

    low = blur_region(img, box, strength=35, feather=False)
    high = blur_region(img, box, strength=2000, feather=False)

    low_std = spatial_std(low[y : y + h, x : x + w])
    high_std = spatial_std(high[y : y + h, x : x + w])

    assert low_std < original_std
    # The critical assertion: much higher strength must actually reduce
    # detail further, not plateau at the same (or a barely lower) level.
    assert high_std < low_std * 0.5
    # At a very high strength relative to region size, it should converge
    # to essentially flat.
    assert high_std < 1.0
