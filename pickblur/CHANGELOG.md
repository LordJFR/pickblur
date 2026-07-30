# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/).

## [0.3.1] - 2026-07-28

### Fixed
- **High blur `strength` values (roughly 500+) could leave a face still
  partially recognizable, no matter how much higher `strength` was set.**
  Root cause: `cv2.GaussianBlur` plateaus once its kernel size grows much
  larger than the region being blurred (an OpenCV border-handling
  artifact) -- past that point, a bigger kernel simply stopped making the
  result any blurrier. `blur_region` now caps the useful Gaussian kernel
  size and blends any additional requested strength toward the region's
  flat average color instead, so increasing `strength` keeps reducing
  detail all the way up to a fully solid, zero-detail patch. Also
  decoupled the feather (soft-edge) blur kernel from `strength`, so the
  edge falloff stays smooth at any strength instead of washing out at
  very high values. Added a regression test
  (`test_high_strength_fully_obscures_detail`) covering this.

## [0.3.0] - 2026-07-28

### Added
- `launcher/` folder: a standalone graphical launcher
  (`pickblur_launcher.py`) with a folder picker, optional output folder,
  blur strength field, and Start button -- lets a user run pickblur
  without opening a terminal. Behaves identically to the `pickblur` CLI
  once started (same review window, same detection/draw/delete/save
  behavior).
- `launcher/build_exe.bat`: builds the launcher into a standalone
  Windows `pickblur.exe` via PyInstaller (`--onefile --windowed`,
  bundling OpenCV, Pillow, Tkinter, and pickblur's own cascade data).
  Must be run on Windows.
- `launcher/README.md`: build instructions, expected file size,
  antivirus/SmartScreen false-positive notes, and troubleshooting.

## [0.2.2] - 2026-07-27

### Changed
- **Removed the "Remove Box" button/mode added in 0.2.1.** Deleting a box
  (auto-detected or manually drawn) is now right-click only again, as in
  0.2.0. Draw mode ("Add Missed Face") is unaffected and still
  automatically resets to normal click-to-toggle mode whenever you
  navigate to another image.

## [0.2.1] - 2026-07-27

### Added
- **"Remove Box" button**: an explicit toggleable mode as an alternative
  to right-click for deleting boxes -- click the button, then click any
  box (auto-detected or manually drawn) to delete it. Click "Stop
  Removing" to return to normal click-to-toggle mode. Right-click delete
  still works too, independent of this mode.
- Draw mode ("Add Missed Face") and Remove mode are now mutually
  exclusive: turning one on automatically turns the other off.

### Changed
- **Draw mode and Remove mode now automatically reset to normal
  click-to-toggle mode whenever you move to a different image** (via
  Next/Previous). Previously, draw mode could stay active across images,
  risking an accidental box being drawn on an image you hadn't reviewed
  yet.

## [0.2.0] - 2026-07-27

### Added
- **"Add Missed Face" draw mode**: click the button, then click-and-drag on
  the canvas to manually box a face the auto-detector missed. Manually
  drawn boxes are rendered with a dashed outline (vs. solid for
  auto-detected boxes) and default to marked-for-blur, since that's the
  overwhelmingly common reason to draw one.
- **Right-click to delete a box** (auto-detected or manual) — useful for
  false positives or a manual box drawn in the wrong place. Selection and
  manual-box bookkeeping are correctly re-indexed after a deletion.
- Tiny/accidental drags (under ~8px) while in draw mode are ignored rather
  than creating junk boxes.
- Status bar now reports how many boxes on the current image were
  manually added.
- README: guidance on tuning `FaceDetector`'s sensitivity
  (`scale_factor`, `min_neighbors`, `min_size`) to catch more faces
  automatically, as a complement to manual drawing.

## [0.1.0] - 2026-07-27

### Added
- Initial release.
- `FaceDetector`: Haar-cascade-based face detection, with the cascade file
  bundled as package data.
- `blur_region` / `blur_selected_faces`: feathered Gaussian blur utilities.
- `PickBlurApp` / `run_app`: interactive Tkinter GUI for reviewing a folder
  of images, marking specific detected faces for blurring (green = unmarked,
  red = marked), with zoom/pan support, and saving results to a
  `blurred_images` output folder. Images with no faces marked are copied
  byte-for-byte rather than re-encoded.
- `pickblur` command-line entry point.
- Unit tests for detection and blurring utilities (GUI import is lazy so
  these run without Tkinter installed).
