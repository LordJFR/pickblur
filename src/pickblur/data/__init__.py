# This subpackage exists solely to hold bundled, non-Python data files
# (currently: a Haar Cascade XML used by FaceDetector). Keeping it as a
# real Python package -- rather than a loose "data/" folder -- lets us
# reliably load its contents with importlib.resources regardless of how
# pickblur was installed (editable install, wheel, zipped egg, etc.).
