"""
pickblur
========

An interactive tool for *selective* face blurring.

Point pickblur at a folder of photos, click on the faces you want to
anonymize (auto-detected faces are outlined in green; clicked faces turn
red), move through the folder one image at a time, and pickblur writes
the results to a ``blurred_images`` folder next to your input.

Public API
----------
FaceDetector
    Detects faces in a BGR image (OpenCV Haar Cascade based).
blur_region
    Blur a single bounding box within an image.
blur_selected_faces
    Blur a collection of bounding boxes within an image.
run_app
    Launch the interactive Tkinter review application.
"""

from ._version import __version__
from .blur_utils import blur_region, blur_selected_faces
from .detector import FaceDetector

__all__ = [
    "__version__",
    "FaceDetector",
    "blur_region",
    "blur_selected_faces",
    "run_app",
]


def run_app(*args, **kwargs):
    """Launch the interactive pickblur review window.

    Imported lazily so that ``import pickblur`` (and use of the
    detector/blur utilities) works even in headless environments that
    don't have Tkinter installed. Tkinter is only required when you
    actually launch the GUI.
    """
    from .gui import run_app as _run_app

    return _run_app(*args, **kwargs)
