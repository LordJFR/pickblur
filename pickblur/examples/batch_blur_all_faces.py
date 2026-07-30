"""Example: blur every detected face in a folder, without the GUI.

Usage:
    python batch_blur_all_faces.py /path/to/photos [/path/to/output]

This demonstrates using pickblur's FaceDetector and blur_selected_faces
directly, for cases where you want to script the blurring decision
yourself (e.g. "blur everyone") instead of using the interactive
click-to-select window (`pickblur` command / `pickblur.run_app`).
"""
from __future__ import annotations

import os
import sys

import cv2

from pickblur import FaceDetector, blur_selected_faces

SUPPORTED_EXTENSIONS = (".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff")


def main() -> int:
    if len(sys.argv) < 2:
        print(f"Usage: python {os.path.basename(__file__)} <input_dir> [output_dir]")
        return 1

    input_dir = sys.argv[1]
    output_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        input_dir, "blurred_images"
    )
    os.makedirs(output_dir, exist_ok=True)

    detector = FaceDetector()
    processed, total_faces = 0, 0

    for filename in sorted(os.listdir(input_dir)):
        if not filename.lower().endswith(SUPPORTED_EXTENSIONS):
            continue

        path = os.path.join(input_dir, filename)
        image = cv2.imread(path)
        if image is None:
            print(f"Skipping unreadable file: {filename}")
            continue

        boxes = detector.detect(image)
        result = blur_selected_faces(image, boxes, strength=40)

        out_path = os.path.join(output_dir, filename)
        cv2.imwrite(out_path, result)

        processed += 1
        total_faces += len(boxes)
        print(f"{filename}: blurred {len(boxes)} face(s)")

    print(f"\nDone. Processed {processed} image(s), blurred {total_faces} face(s) total.")
    print(f"Output written to: {output_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
