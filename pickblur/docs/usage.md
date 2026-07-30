# pickblur — extended usage & API reference

See the top-level [README.md](../README.md) for installation and the
quick-start CLI/GUI usage. This document covers the Python API in more
detail, for anyone integrating pickblur's detection/blurring pieces into
their own scripts or pipelines rather than using the interactive GUI.

## `pickblur.FaceDetector`

```python
from pickblur import FaceDetector

detector = FaceDetector(
    scale_factor=1.1,     # how much the image is downscaled at each step
    min_neighbors=5,       # higher = fewer false positives, may miss faces
    min_size=(30, 30),     # ignore faces smaller than this, in pixels
)
```

`detector.detect(image_bgr)` takes a BGR image as loaded by `cv2.imread`
and returns a list of `(x, y, w, h)` bounding boxes in pixel coordinates,
sorted left-to-right.

If you want to supply your own cascade file (e.g. a profile-face cascade,
or a cascade you've trained yourself):

```python
detector = FaceDetector(cascade_path="/path/to/your_cascade.xml")
```

## `pickblur.blur_region` / `pickblur.blur_selected_faces`

```python
from pickblur import blur_region, blur_selected_faces

# Blur a single box
blurred = blur_region(image, box=(x, y, w, h), strength=35, feather=True)

# Blur several boxes at once
blurred = blur_selected_faces(image, boxes=[box1, box2], strength=35)
```

- `strength` controls the Gaussian blur kernel size — higher values blur
  more heavily. It's internally forced to a positive odd integer.
- `feather=True` (the default) blends the blur into the surrounding image
  using a soft elliptical mask, avoiding a harsh rectangular seam.
  `feather=False` hard-blurs the entire rectangular box.
- Neither function mutates the input image; both return a new array.

## `pickblur.run_app`

```python
from pickblur import run_app

run_app(
    input_dir="photos/",
    output_dir="photos/blurred_images",   # optional, this is the default
    strength=35,
    detector=None,                          # optional custom FaceDetector
)
```

This blocks until the user closes the review window (or clicks "Finish &
Save All").

## Building a batch pipeline without the GUI

If you already know which faces to blur programmatically (e.g. from some
other matching logic), you don't need the GUI at all:

```python
import os
import cv2
from pickblur import FaceDetector, blur_selected_faces

detector = FaceDetector()
input_dir, output_dir = "photos", "photos/blurred_images"
os.makedirs(output_dir, exist_ok=True)

for filename in os.listdir(input_dir):
    path = os.path.join(input_dir, filename)
    image = cv2.imread(path)
    if image is None:
        continue

    boxes = detector.detect(image)
    # ... your own logic to choose which of `boxes` to blur ...
    chosen_boxes = boxes  # example: blur everyone

    result = blur_selected_faces(image, chosen_boxes, strength=40)
    cv2.imwrite(os.path.join(output_dir, filename), result)
```
