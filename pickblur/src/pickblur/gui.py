"""Interactive review GUI for pickblur.

Workflow
--------
1. Load every supported image in ``input_dir``.
2. For each image, auto-detect faces and draw a **green** box around each.
3. The user clicks a box to mark it for blurring; the box turns **red**.
   Clicking it again reverts it to green (unmarked).
4. If the detector missed a face, click "Add Missed Face" to enter draw
   mode, then click-and-drag on the canvas to draw a box around it. New
   boxes are marked for blurring (red) by default, since the whole point
   of drawing one is almost always to blur a face the detector missed.
5. To delete a box entirely (whether auto-detected or manually drawn),
   right-click it -- this works regardless of whether draw mode is on.
6. Draw mode automatically switches back to normal click-to-toggle mode
   whenever you move to another image via Next/Previous -- so you never
   accidentally start drawing a box on a new image you haven't looked
   at yet.
7. "Next" / "Previous" move between images; selections, manually drawn
   boxes, and deletions are all remembered.
8. "Finish & Save" (or clicking "Next" past the last image) blurs every
   marked face in every image and writes the results to
   ``<input_dir>/blurred_images/`` (or a custom output directory),
   preserving original filenames.

The GUI is intentionally built on Tkinter + Pillow only, so that
``pip install pickblur`` is enough to run it -- no extra GUI toolkit
(Qt, wx, ...) is required.
"""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from typing import List, Optional, Set, Tuple

import cv2
import numpy as np

try:
    import tkinter as tk
    from tkinter import messagebox, ttk
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "pickblur's GUI requires Tkinter, which ships with most standard "
        "Python installations. On Debian/Ubuntu you may need to install "
        "it separately: `sudo apt-get install python3-tk`."
    ) from exc

try:
    from PIL import Image, ImageTk
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "pickblur's GUI requires Pillow. Install it with `pip install Pillow`."
    ) from exc

from .blur_utils import blur_selected_faces
from .detector import BoundingBox, FaceDetector

SUPPORTED_EXTENSIONS = (".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff")

GREEN = "#2ecc71"
RED = "#e74c3c"
AMBER = "#f1c40f"
CANVAS_BG = "#1e1e1e"

MAX_INITIAL_DISPLAY_W = 1000
MAX_INITIAL_DISPLAY_H = 680
ZOOM_STEP = 1.25
MIN_ZOOM = 0.2
MAX_ZOOM = 5.0

# Minimum size (in original-image pixels) for a manually drawn box to be
# accepted. Prevents accidental clicks/tiny drags from creating junk boxes.
MIN_MANUAL_BOX_SIZE = 8


@dataclass
class ImageState:
    """Holds everything pickblur needs to remember about one image."""

    path: str
    boxes: List[BoundingBox] = field(default_factory=list)
    selected: Set[int] = field(default_factory=set)
    manual: Set[int] = field(default_factory=set)  # indices of user-drawn boxes


class PickBlurApp:
    """The main application window."""

    def __init__(
        self,
        input_dir: str,
        output_dir: Optional[str] = None,
        strength: int = 35,
        detector: Optional[FaceDetector] = None,
    ) -> None:
        self.input_dir = os.path.abspath(input_dir)
        self.output_dir = os.path.abspath(
            output_dir or os.path.join(self.input_dir, "blurred_images")
        )
        self.strength = strength
        self.detector = detector or FaceDetector()

        self.image_paths = self._collect_images(self.input_dir)
        if not self.image_paths:
            raise FileNotFoundError(
                f"No supported images found in {self.input_dir!r}. "
                f"Supported extensions: {SUPPORTED_EXTENSIONS}"
            )

        self.states: List[ImageState] = [ImageState(path=p) for p in self.image_paths]
        self.index = 0
        self.zoom = 1.0
        self.base_scale = 1.0
        self._tk_image = None  # keep a reference so it isn't garbage collected
        self._current_cv_image: Optional[np.ndarray] = None

        # "Add Missed Face" draw-mode state
        self.draw_mode = False
        self._drag_start: Optional[Tuple[float, float]] = None
        self._preview_rect_id: Optional[int] = None

        self.root = tk.Tk()
        self.root.title("pickblur -- click faces to mark them for blurring")
        self.root.geometry(f"{MAX_INITIAL_DISPLAY_W + 40}x{MAX_INITIAL_DISPLAY_H + 140}")

        self._build_widgets()
        self._update_hint()
        self._load_current_image(run_detection=True)

        self.root.mainloop()

    # ------------------------------------------------------------------ #
    # Setup
    # ------------------------------------------------------------------ #
    @staticmethod
    def _collect_images(directory: str) -> List[str]:
        paths = []
        for name in sorted(os.listdir(directory)):
            if name.lower().endswith(SUPPORTED_EXTENSIONS):
                paths.append(os.path.join(directory, name))
        return paths

    def _build_widgets(self) -> None:
        top_bar = ttk.Frame(self.root)
        top_bar.pack(side=tk.TOP, fill=tk.X, padx=8, pady=6)

        self.status_label = ttk.Label(top_bar, text="", anchor="w")
        self.status_label.pack(side=tk.LEFT)

        self.hint_label = ttk.Label(
            top_bar,
            text="",
            foreground="#888888",
        )
        self.hint_label.pack(side=tk.RIGHT)

        # Canvas with scrollbars, so panning works while zoomed in.
        canvas_frame = ttk.Frame(self.root)
        canvas_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=8)

        self.h_scroll = ttk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL)
        self.v_scroll = ttk.Scrollbar(canvas_frame, orient=tk.VERTICAL)
        self.canvas = tk.Canvas(
            canvas_frame,
            bg=CANVAS_BG,
            xscrollcommand=self.h_scroll.set,
            yscrollcommand=self.v_scroll.set,
            highlightthickness=0,
        )
        self.h_scroll.config(command=self.canvas.xview)
        self.v_scroll.config(command=self.canvas.yview)

        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.v_scroll.grid(row=0, column=1, sticky="ns")
        self.h_scroll.grid(row=1, column=0, sticky="ew")
        canvas_frame.rowconfigure(0, weight=1)
        canvas_frame.columnconfigure(0, weight=1)

        self.canvas.bind("<Button-1>", self._on_button1_press)
        self.canvas.bind("<B1-Motion>", self._on_button1_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_button1_release)
        # Right-click (Button-3) deletes whichever box is under the cursor,
        # whether it was auto-detected or manually drawn -- handy for
        # removing false positives or a manual box drawn in the wrong spot.
        self.canvas.bind("<Button-3>", self._on_canvas_right_click)
        # Mouse-wheel zoom: Windows/macOS send <MouseWheel>, Linux sends
        # <Button-4>/<Button-5>.
        self.canvas.bind("<MouseWheel>", self._on_mouse_wheel)
        self.canvas.bind("<Button-4>", lambda e: self._zoom_at(e, ZOOM_STEP))
        self.canvas.bind("<Button-5>", lambda e: self._zoom_at(e, 1 / ZOOM_STEP))

        # Bottom control bar.
        bottom_bar = ttk.Frame(self.root)
        bottom_bar.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=8)

        ttk.Button(bottom_bar, text="Previous", command=self.go_previous).pack(
            side=tk.LEFT, padx=2
        )
        self.next_button = ttk.Button(bottom_bar, text="Next", command=self.go_next)
        self.next_button.pack(side=tk.LEFT, padx=2)

        ttk.Separator(bottom_bar, orient=tk.VERTICAL).pack(
            side=tk.LEFT, fill=tk.Y, padx=8
        )

        ttk.Button(bottom_bar, text="Zoom In (+)", command=lambda: self._zoom(ZOOM_STEP)).pack(
            side=tk.LEFT, padx=2
        )
        ttk.Button(
            bottom_bar, text="Zoom Out (-)", command=lambda: self._zoom(1 / ZOOM_STEP)
        ).pack(side=tk.LEFT, padx=2)
        ttk.Button(bottom_bar, text="Reset Zoom", command=self._reset_zoom).pack(
            side=tk.LEFT, padx=2
        )

        ttk.Separator(bottom_bar, orient=tk.VERTICAL).pack(
            side=tk.LEFT, fill=tk.Y, padx=8
        )

        ttk.Separator(bottom_bar, orient=tk.VERTICAL).pack(
            side=tk.LEFT, fill=tk.Y, padx=8
        )

        self.draw_button = ttk.Button(
            bottom_bar, text="Add Missed Face", command=self._toggle_draw_mode
        )
        self.draw_button.pack(side=tk.LEFT, padx=2)

        ttk.Button(
            bottom_bar, text="Clear selections (this image)", command=self._clear_selection
        ).pack(side=tk.LEFT, padx=2)

        ttk.Button(
            bottom_bar, text="Finish && Save All", command=self.finish_and_save
        ).pack(side=tk.RIGHT, padx=2)

    # ------------------------------------------------------------------ #
    # Image loading / rendering
    # ------------------------------------------------------------------ #
    @property
    def state(self) -> ImageState:
        return self.states[self.index]

    def _load_current_image(self, run_detection: bool = False) -> None:
        # Always return to plain click-to-toggle mode on a fresh image, so
        # the user never accidentally starts drawing/deleting boxes on an
        # image they haven't looked at yet.
        self._reset_interaction_mode()

        state = self.state
        image_bgr = cv2.imread(state.path)
        if image_bgr is None:
            messagebox.showwarning(
                "Could not read image", f"Skipping unreadable file:\n{state.path}"
            )
            self._current_cv_image = None
            self._advance_after_unreadable()
            return

        self._current_cv_image = image_bgr

        if run_detection and not state.boxes:
            state.boxes = self.detector.detect(image_bgr)

        h, w = image_bgr.shape[:2]
        self.base_scale = min(
            1.0, MAX_INITIAL_DISPLAY_W / w, MAX_INITIAL_DISPLAY_H / h
        )
        self.zoom = 1.0
        self._render()
        self._update_status()

    def _advance_after_unreadable(self) -> None:
        if self.index < len(self.states) - 1:
            self.index += 1
            self._load_current_image(run_detection=True)

    def _render(self) -> None:
        if self._current_cv_image is None:
            return
        image_bgr = self._current_cv_image
        scale = self.base_scale * self.zoom
        h, w = image_bgr.shape[:2]
        disp_w, disp_h = max(1, int(w * scale)), max(1, int(h * scale))

        image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        pil_image = Image.fromarray(image_rgb).resize((disp_w, disp_h), Image.LANCZOS)
        self._tk_image = ImageTk.PhotoImage(pil_image)

        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._tk_image, tags="bg")
        self.canvas.config(scrollregion=(0, 0, disp_w, disp_h))

        state = self.state
        for i, (x, y, bw, bh) in enumerate(state.boxes):
            color = RED if i in state.selected else GREEN
            x0, y0 = x * scale, y * scale
            x1, y1 = (x + bw) * scale, (y + bh) * scale
            dash = (5, 3) if i in state.manual else None
            self.canvas.create_rectangle(
                x0, y0, x1, y1, outline=color, width=3, dash=dash,
                tags=(f"box-{i}", "box"),
            )

    def _update_status(self) -> None:
        state = self.state
        n_faces = len(state.boxes)
        n_selected = len(state.selected)
        n_manual = len(state.manual)
        filename = os.path.basename(state.path)
        manual_note = f", {n_manual} manually added" if n_manual else ""
        self.status_label.config(
            text=(
                f"Image {self.index + 1} / {len(self.states)}   |   {filename}   |   "
                f"{n_faces} face(s) detected{manual_note}, {n_selected} marked for blur   |   "
                f"zoom {self.zoom * self.base_scale * 100:.0f}%"
            )
        )
        self.next_button.config(
            text="Finish && Save All" if self.index == len(self.states) - 1 else "Next"
        )

    def _update_hint(self) -> None:
        if self.draw_mode:
            self.hint_label.config(
                text=(
                    "Draw mode: click-and-drag to box a missed face "
                    "(added as marked for blur). Click 'Add Missed Face' again to stop."
                )
            )
        else:
            self.hint_label.config(
                text=(
                    "Click a box to mark/unmark for blurring. "
                    "Right-click a box to delete it."
                )
            )

    # ------------------------------------------------------------------ #
    # Interaction
    # ------------------------------------------------------------------ #
    def _canvas_to_image_coords(self, event: "tk.Event") -> Tuple[float, float]:
        canvas_x = self.canvas.canvasx(event.x)
        canvas_y = self.canvas.canvasy(event.y)
        scale = self.base_scale * self.zoom
        return canvas_x / scale, canvas_y / scale

    def _box_index_at(self, img_x: float, img_y: float) -> Optional[int]:
        for i, (x, y, w, h) in enumerate(self.state.boxes):
            if x <= img_x <= x + w and y <= img_y <= y + h:
                return i
        return None

    def _on_canvas_click(self, event: "tk.Event") -> None:
        """Toggle the marked/unmarked state of whichever box is clicked."""
        if self._current_cv_image is None:
            return
        img_x, img_y = self._canvas_to_image_coords(event)
        i = self._box_index_at(img_x, img_y)
        if i is None:
            return
        state = self.state
        if i in state.selected:
            state.selected.remove(i)
        else:
            state.selected.add(i)
        self._render()
        self._update_status()

    def _on_canvas_right_click(self, event: "tk.Event") -> None:
        """Delete whichever box (auto-detected or manual) is right-clicked."""
        if self._current_cv_image is None:
            return
        img_x, img_y = self._canvas_to_image_coords(event)
        i = self._box_index_at(img_x, img_y)
        if i is None:
            return
        self._delete_box(i)

    def _delete_box(self, index: int) -> None:
        """Remove box ``index`` and correctly re-index selected/manual sets."""
        state = self.state
        del state.boxes[index]

        def _reindex(indices: Set[int]) -> Set[int]:
            result = set()
            for i in indices:
                if i == index:
                    continue  # the deleted box itself
                result.add(i - 1 if i > index else i)
            return result

        state.selected = _reindex(state.selected)
        state.manual = _reindex(state.manual)
        self._render()
        self._update_status()

    def _toggle_draw_mode(self) -> None:
        self.draw_mode = not self.draw_mode
        self._drag_start = None
        if self._preview_rect_id is not None:
            self.canvas.delete(self._preview_rect_id)
            self._preview_rect_id = None
        self.draw_button.config(text="Stop Adding" if self.draw_mode else "Add Missed Face")
        self._update_hint()

    def _reset_interaction_mode(self) -> None:
        """Return to plain click-to-toggle mode, e.g. when changing images.

        Called whenever we navigate to a different image, so draw mode
        never silently carries over onto an image the user hasn't looked
        at yet -- avoiding accidentally drawing a box on the wrong image.
        """
        changed = self.draw_mode
        self.draw_mode = False
        self._drag_start = None
        if self._preview_rect_id is not None:
            self.canvas.delete(self._preview_rect_id)
            self._preview_rect_id = None
        if hasattr(self, "draw_button"):
            self.draw_button.config(text="Add Missed Face")
        if changed:
            self._update_hint()

    def _on_button1_press(self, event: "tk.Event") -> None:
        if self._current_cv_image is None:
            return
        if not self.draw_mode:
            self._on_canvas_click(event)
            return
        # Start a new drag-to-draw rectangle.
        cx, cy = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        self._drag_start = (cx, cy)
        self._preview_rect_id = self.canvas.create_rectangle(
            cx, cy, cx, cy, outline=AMBER, width=2, dash=(4, 2)
        )

    def _on_button1_drag(self, event: "tk.Event") -> None:
        if not self.draw_mode or self._drag_start is None or self._preview_rect_id is None:
            return
        cx, cy = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        x0, y0 = self._drag_start
        self.canvas.coords(self._preview_rect_id, x0, y0, cx, cy)

    def _on_button1_release(self, event: "tk.Event") -> None:
        if not self.draw_mode or self._drag_start is None:
            return

        x0, y0 = self._drag_start
        x1, y1 = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)

        if self._preview_rect_id is not None:
            self.canvas.delete(self._preview_rect_id)
            self._preview_rect_id = None
        self._drag_start = None

        scale = self.base_scale * self.zoom
        img_x0, img_y0 = min(x0, x1) / scale, min(y0, y1) / scale
        img_x1, img_y1 = max(x0, x1) / scale, max(y0, y1) / scale

        h, w = self._current_cv_image.shape[:2]
        img_x0 = max(0, min(img_x0, w))
        img_x1 = max(0, min(img_x1, w))
        img_y0 = max(0, min(img_y0, h))
        img_y1 = max(0, min(img_y1, h))

        box_w, box_h = img_x1 - img_x0, img_y1 - img_y0
        if box_w < MIN_MANUAL_BOX_SIZE or box_h < MIN_MANUAL_BOX_SIZE:
            # Treat as an accidental click/tiny drag rather than a real box.
            return

        new_box: BoundingBox = (int(img_x0), int(img_y0), int(box_w), int(box_h))
        state = self.state
        state.boxes.append(new_box)
        new_index = len(state.boxes) - 1
        state.manual.add(new_index)
        # Manually drawn boxes default to "marked for blur" (red), since a
        # face is almost always drawn specifically because it's missing
        # and needs to be blurred.
        state.selected.add(new_index)

        self._render()
        self._update_status()

    def _clear_selection(self) -> None:
        self.state.selected.clear()
        self._render()
        self._update_status()

    def _zoom(self, factor: float) -> None:
        new_zoom = min(MAX_ZOOM, max(MIN_ZOOM, self.zoom * factor))
        self.zoom = new_zoom
        self._render()
        self._update_status()

    def _zoom_at(self, event: "tk.Event", factor: float) -> None:
        self._zoom(factor)

    def _on_mouse_wheel(self, event: "tk.Event") -> None:
        factor = ZOOM_STEP if event.delta > 0 else 1 / ZOOM_STEP
        self._zoom(factor)

    def _reset_zoom(self) -> None:
        self.zoom = 1.0
        self._render()
        self._update_status()

    # ------------------------------------------------------------------ #
    # Navigation
    # ------------------------------------------------------------------ #
    def go_previous(self) -> None:
        if self.index > 0:
            self.index -= 1
            self._load_current_image(run_detection=True)

    def go_next(self) -> None:
        if self.index < len(self.states) - 1:
            self.index += 1
            self._load_current_image(run_detection=True)
        else:
            self.finish_and_save()

    # ------------------------------------------------------------------ #
    # Saving
    # ------------------------------------------------------------------ #
    def finish_and_save(self) -> None:
        os.makedirs(self.output_dir, exist_ok=True)
        saved, blurred_count = 0, 0

        for state in self.states:
            selected_boxes = [state.boxes[i] for i in sorted(state.selected)]
            out_path = os.path.join(self.output_dir, os.path.basename(state.path))

            if not selected_boxes:
                # No faces marked on this image: copy the original file
                # byte-for-byte rather than decoding + re-encoding it,
                # which would otherwise introduce needless JPEG
                # re-compression artifacts and lose any EXIF/metadata.
                shutil.copy2(state.path, out_path)
                saved += 1
                continue

            image_bgr = cv2.imread(state.path)
            if image_bgr is None:
                continue
            output_image = blur_selected_faces(
                image_bgr, selected_boxes, strength=self.strength
            )
            blurred_count += len(selected_boxes)
            cv2.imwrite(out_path, output_image)
            saved += 1

        messagebox.showinfo(
            "pickblur -- done",
            f"Saved {saved} image(s) to:\n{self.output_dir}\n\n"
            f"Total faces blurred: {blurred_count}",
        )
        self.root.destroy()


def run_app(
    input_dir: str,
    output_dir: Optional[str] = None,
    strength: int = 35,
    detector: Optional[FaceDetector] = None,
) -> None:
    """Launch the pickblur review window.

    Parameters
    ----------
    input_dir:
        Folder containing the images to review.
    output_dir:
        Where blurred results are written. Defaults to
        ``<input_dir>/blurred_images``.
    strength:
        Blur intensity passed to :func:`pickblur.blur_utils.blur_region`.
    detector:
        Optional pre-configured :class:`~pickblur.detector.FaceDetector`.
    """
    PickBlurApp(
        input_dir=input_dir,
        output_dir=output_dir,
        strength=strength,
        detector=detector,
    )
