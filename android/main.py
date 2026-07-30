"""pickblur Android app.

A touch-native front-end for the same detection/blur logic pickblur uses
on desktop (see pickblur_core/, vendored from src/pickblur/). Mobile UX
differs from the desktop Tkinter app in a few deliberate ways:

- No folder path field: photos are picked via the native Android photo
  picker (through plyer.filechooser), since "type a folder path" isn't
  how anyone uses a phone.
- No right-click (phones don't have one): deleting a box uses an
  explicit "Remove" mode toggle instead, tap a box to delete it -- the
  same approach desktop pickblur briefly had and then removed in favor
  of right-click, but here it's the only sensible option.
- "Add Missed Face" works the same way conceptually as desktop: toggle
  the mode, then drag a box on the image. New boxes still default to
  selected (marked for blur), for the same reason as desktop: you drew
  it because it's missing, and about to be blurred.

IMPORTANT / UNVERIFIED: this file has been checked for import correctness
and basic logic (see the accompanying README's "What's actually been
verified" section), but it has NOT been run in an actual Kivy window or
on a real device/emulator -- that wasn't possible in the environment this
was developed in. Touch-coordinate math in FaceImageView in particular is
the kind of thing that often needs a small empirical correction once you
can actually see it running. Budget time for that.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import List, Optional, Set, Tuple

import cv2

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line
from kivy.properties import BooleanProperty, ListProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.utils import platform

from pickblur_core.blur_utils import blur_selected_faces
from pickblur_core.detector import FaceDetector

BoundingBox = Tuple[int, int, int, int]

GREEN = (0.18, 0.80, 0.44, 1)
RED = (0.91, 0.30, 0.24, 1)
AMBER = (0.95, 0.77, 0.06, 1)

MIN_MANUAL_BOX_SIZE = 8  # in original-image pixels, same rationale as desktop


def _resolve_picked_path(raw_path: str) -> str:
    """Turn whatever plyer's filechooser returned into a real local path.

    On desktop, plyer returns normal filesystem paths already. On
    Android, depending on plyer/Android version, it may return a
    content:// URI instead of a direct path, which cv2.imread can't read.
    androidstorage4kivy is the standard community solution for resolving
    that -- copying the content into the app's own storage and returning
    a real path to it. Imported lazily so this module still loads fine
    on desktop, where the package isn't installed/needed.
    """
    if platform != "android":
        return raw_path
    if not raw_path.startswith("content://"):
        return raw_path
    try:
        from androidstorage4kivy import SharedStorage

        return SharedStorage().copy_from_shared(raw_path)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "Could not resolve a picked Android photo to a local file. "
            "This usually means androidstorage4kivy needs to be added to "
            f"buildozer.spec's requirements. Original error: {exc}"
        ) from exc


@dataclass
class ImageState:
    path: str
    boxes: List[BoundingBox] = field(default_factory=list)
    selected: Set[int] = field(default_factory=set)
    manual: Set[int] = field(default_factory=set)


class FaceImageView(Image):
    """Displays one photo with green/red/amber face-box overlays and
    handles tap-to-toggle, tap-to-remove, and drag-to-draw touch input.
    """

    mode = StringProperty("select")  # "select" | "draw" | "remove"

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.fit_mode = "contain"  # scale to fit, preserving aspect ratio
        self.boxes: List[BoundingBox] = []
        self.selected: Set[int] = set()
        self.manual: Set[int] = set()
        self.on_box_change = None  # callback set by the review screen
        self._drag_start_img: Optional[Tuple[float, float]] = None
        self._drag_current_img: Optional[Tuple[float, float]] = None
        self.bind(size=self._redraw, pos=self._redraw, texture=self._redraw)

    # -- coordinate mapping -------------------------------------------------
    def _display_rect(self) -> Optional[Tuple[float, float, float, float, float]]:
        """Return (origin_x, origin_y, disp_w, disp_h, scale) for the
        currently displayed image within this widget's bounds, or None
        if nothing is loaded yet. `scale` converts original-image pixels
        to on-screen pixels.
        """
        if self.texture is None:
            return None
        img_w, img_h = self.texture.size
        if img_w == 0 or img_h == 0:
            return None
        disp_w, disp_h = self.norm_image_size
        if disp_w == 0 or disp_h == 0:
            return None
        origin_x = self.center_x - disp_w / 2
        origin_y = self.center_y - disp_h / 2
        scale = disp_w / img_w
        return origin_x, origin_y, disp_w, disp_h, scale

    def _touch_to_image_coords(self, touch) -> Optional[Tuple[float, float]]:
        rect = self._display_rect()
        if rect is None:
            return None
        origin_x, origin_y, disp_w, disp_h, scale = rect
        if not (origin_x <= touch.x <= origin_x + disp_w):
            return None
        if not (origin_y <= touch.y <= origin_y + disp_h):
            return None
        img_x = (touch.x - origin_x) / scale
        # Kivy's y-axis increases upward; image pixel rows increase
        # downward, so flip.
        img_y = (disp_h - (touch.y - origin_y)) / scale
        return img_x, img_y

    def _box_index_at(self, img_x: float, img_y: float) -> Optional[int]:
        for i, (x, y, w, h) in enumerate(self.boxes):
            if x <= img_x <= x + w and y <= img_y <= y + h:
                return i
        return None

    # -- touch handling -------------------------------------------------
    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        coords = self._touch_to_image_coords(touch)
        if coords is None:
            return super().on_touch_down(touch)

        if self.mode == "draw":
            self._drag_start_img = coords
            self._drag_current_img = coords
            touch.grab(self)
            self._redraw()
            return True

        img_x, img_y = coords
        i = self._box_index_at(img_x, img_y)
        if i is None:
            return True

        if self.mode == "remove":
            self._delete_box(i)
        else:  # "select"
            if i in self.selected:
                self.selected.discard(i)
            else:
                self.selected.add(i)
            self._redraw()
            self._notify_change()
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is self and self.mode == "draw":
            coords = self._touch_to_image_coords(touch)
            if coords is not None:
                self._drag_current_img = coords
                self._redraw()
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.grab_current is self and self.mode == "draw":
            touch.ungrab(self)
            start = self._drag_start_img
            end = self._drag_current_img
            self._drag_start_img = None
            self._drag_current_img = None
            if start and end:
                self._finish_draw(start, end)
            self._redraw()
            return True
        return super().on_touch_up(touch)

    def _finish_draw(self, start: Tuple[float, float], end: Tuple[float, float]) -> None:
        x0, y0 = start
        x1, y1 = end
        rect = self._display_rect()
        img_w = self.texture.size[0] if self.texture else 0
        img_h = self.texture.size[1] if self.texture else 0

        bx0, bx1 = sorted((x0, x1))
        by0, by1 = sorted((y0, y1))
        bx0, bx1 = max(0, bx0), min(img_w, bx1)
        by0, by1 = max(0, by0), min(img_h, by1)

        w, h = bx1 - bx0, by1 - by0
        if w < MIN_MANUAL_BOX_SIZE or h < MIN_MANUAL_BOX_SIZE:
            return  # accidental tap/tiny drag, same as desktop

        new_box: BoundingBox = (int(bx0), int(by0), int(w), int(h))
        self.boxes.append(new_box)
        idx = len(self.boxes) - 1
        self.manual.add(idx)
        self.selected.add(idx)  # default: marked for blur, same as desktop
        self._notify_change()

    def _delete_box(self, index: int) -> None:
        del self.boxes[index]

        def _reindex(indices: Set[int]) -> Set[int]:
            return {(i - 1 if i > index else i) for i in indices if i != index}

        self.selected = _reindex(self.selected)
        self.manual = _reindex(self.manual)
        self._redraw()
        self._notify_change()

    def _notify_change(self) -> None:
        if self.on_box_change:
            self.on_box_change()

    # -- rendering -------------------------------------------------
    def _redraw(self, *_args) -> None:
        self.canvas.after.clear()
        rect = self._display_rect()
        if rect is None:
            return
        origin_x, origin_y, disp_w, disp_h, scale = rect

        with self.canvas.after:
            for i, (x, y, w, h) in enumerate(self.boxes):
                color = RED if i in self.selected else GREEN
                Color(*color)
                sx0 = origin_x + x * scale
                sy0 = origin_y + disp_h - (y + h) * scale
                sw = w * scale
                sh = h * scale
                Line(rectangle=(sx0, sy0, sw, sh), width=1.6)

            if self._drag_start_img and self._drag_current_img:
                x0, y0 = self._drag_start_img
                x1, y1 = self._drag_current_img
                bx0, bx1 = sorted((x0, x1))
                by0, by1 = sorted((y0, y1))
                Color(*AMBER)
                sx0 = origin_x + bx0 * scale
                sy0 = origin_y + disp_h - by1 * scale
                Line(
                    rectangle=(sx0, sy0, (bx1 - bx0) * scale, (by1 - by0) * scale),
                    width=1.6,
                    dash_length=6,
                    dash_offset=3,
                )


class PickerScreen(Screen):
    """First screen: pick photos, then go to the review screen."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.selected_paths: List[str] = []

        root = BoxLayout(orientation="vertical", padding=24, spacing=16)
        root.add_widget(Label(text="pickblur", font_size=32, size_hint=(1, 0.15)))
        root.add_widget(
            Label(
                text="Select photos, then review and blur specific faces.",
                size_hint=(1, 0.1),
            )
        )
        self.status_label = Label(text="No photos selected yet.", size_hint=(1, 0.15))
        root.add_widget(self.status_label)

        pick_button = Button(text="Select Photos", size_hint=(1, 0.2), font_size=20)
        pick_button.bind(on_release=self._pick_photos)
        root.add_widget(pick_button)

        self.start_button = Button(
            text="Start Review", size_hint=(1, 0.2), font_size=20, disabled=True
        )
        self.start_button.bind(on_release=self._start_review)
        root.add_widget(self.start_button)

        self.add_widget(root)

    def _pick_photos(self, *_args) -> None:
        try:
            from plyer import filechooser

            filechooser.open_file(
                multiple=True,
                filters=[("Images", "*.jpg", "*.jpeg", "*.png", "*.bmp", "*.webp")],
                on_selection=self._on_photos_selected,
            )
        except Exception as exc:  # noqa: BLE001
            self.status_label.text = f"Couldn't open photo picker: {exc}"

    def _on_photos_selected(self, selection) -> None:
        if not selection:
            return
        resolved = []
        for raw_path in selection:
            try:
                resolved.append(_resolve_picked_path(raw_path))
            except Exception as exc:  # noqa: BLE001
                self.status_label.text = f"Couldn't load a selected photo: {exc}"
                return
        self.selected_paths = resolved
        self.status_label.text = f"{len(resolved)} photo(s) selected."
        self.start_button.disabled = False

    def _start_review(self, *_args) -> None:
        review_screen = self.manager.get_screen("review")
        review_screen.load_photos(self.selected_paths)
        self.manager.current = "review"


class ReviewScreen(Screen):
    """Second screen: the actual face review/blur workflow."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.states: List[ImageState] = []
        self.index = 0
        self.detector = FaceDetector()

        root = BoxLayout(orientation="vertical")

        self.status_label = Label(text="", size_hint=(1, 0.08))
        root.add_widget(self.status_label)

        self.image_view = FaceImageView(size_hint=(1, 0.72))
        self.image_view.on_box_change = self._update_status
        root.add_widget(self.image_view)

        nav_row = BoxLayout(size_hint=(1, 0.1), spacing=8, padding=8)
        self.prev_button = Button(text="Previous")
        self.prev_button.bind(on_release=lambda *_: self._go(-1))
        self.next_button = Button(text="Next")
        self.next_button.bind(on_release=lambda *_: self._go(1))
        nav_row.add_widget(self.prev_button)
        nav_row.add_widget(self.next_button)
        root.add_widget(nav_row)

        mode_row = BoxLayout(size_hint=(1, 0.1), spacing=8, padding=8)
        self.draw_button = Button(text="Add Missed Face")
        self.draw_button.bind(on_release=self._toggle_draw)
        self.remove_button = Button(text="Remove Box")
        self.remove_button.bind(on_release=self._toggle_remove)
        mode_row.add_widget(self.draw_button)
        mode_row.add_widget(self.remove_button)
        root.add_widget(mode_row)

        finish_row = BoxLayout(size_hint=(1, 0.1), padding=8)
        finish_button = Button(text="Finish && Save All", font_size=18)
        finish_button.bind(on_release=self._finish_and_save)
        finish_row.add_widget(finish_button)
        root.add_widget(finish_row)

        self.add_widget(root)

    def load_photos(self, paths: List[str]) -> None:
        self.states = [ImageState(path=p) for p in paths]
        self.index = 0
        self._load_current()

    def _load_current(self) -> None:
        self.image_view.mode = "select"
        self.draw_button.text = "Add Missed Face"
        self.remove_button.text = "Remove Box"

        state = self.states[self.index]
        image_bgr = cv2.imread(state.path)
        if image_bgr is None:
            self.status_label.text = f"Couldn't read {os.path.basename(state.path)}, skipping."
            Clock.schedule_once(lambda *_: self._go(1), 0.5)
            return

        if not state.boxes:
            state.boxes = self.detector.detect(image_bgr)

        self.image_view.source = state.path
        self.image_view.reload()
        self.image_view.boxes = state.boxes
        self.image_view.selected = state.selected
        self.image_view.manual = state.manual
        Clock.schedule_once(lambda *_: self.image_view._redraw(), 0)
        self._update_status()

    def _update_status(self) -> None:
        state = self.states[self.index]
        state.selected = self.image_view.selected
        state.manual = self.image_view.manual
        n_faces = len(state.boxes)
        n_selected = len(state.selected)
        self.status_label.text = (
            f"{self.index + 1}/{len(self.states)}  |  "
            f"{n_faces} face(s), {n_selected} marked for blur"
        )
        self.next_button.text = (
            "Finish" if self.index == len(self.states) - 1 else "Next"
        )

    def _go(self, delta: int) -> None:
        new_index = self.index + delta
        if 0 <= new_index < len(self.states):
            self.index = new_index
            self._load_current()
        elif delta > 0:
            self._finish_and_save()

    def _toggle_draw(self, *_args) -> None:
        if self.image_view.mode == "draw":
            self.image_view.mode = "select"
            self.draw_button.text = "Add Missed Face"
        else:
            self.image_view.mode = "draw"
            self.draw_button.text = "Stop Adding"
            self.image_view.mode = "draw"
            self.remove_button.text = "Remove Box"

    def _toggle_remove(self, *_args) -> None:
        if self.image_view.mode == "remove":
            self.image_view.mode = "select"
            self.remove_button.text = "Remove Box"
        else:
            self.image_view.mode = "remove"
            self.remove_button.text = "Stop Removing"
            self.draw_button.text = "Add Missed Face"

    def _finish_and_save(self, *_args) -> None:
        app = App.get_running_app()
        output_dir = app.output_dir()
        os.makedirs(output_dir, exist_ok=True)

        saved, blurred_count = 0, 0
        for state in self.states:
            selected_boxes = [state.boxes[i] for i in sorted(state.selected)]
            out_path = os.path.join(output_dir, os.path.basename(state.path))
            if not selected_boxes:
                image_bgr = cv2.imread(state.path)
                if image_bgr is not None:
                    cv2.imwrite(out_path, image_bgr)
                    saved += 1
                continue
            image_bgr = cv2.imread(state.path)
            if image_bgr is None:
                continue
            result = blur_selected_faces(image_bgr, selected_boxes, strength=40)
            blurred_count += len(selected_boxes)
            cv2.imwrite(out_path, result)
            saved += 1

        popup = Popup(
            title="pickblur",
            content=Label(
                text=(
                    f"Saved {saved} photo(s) to:\n{output_dir}\n\n"
                    f"Total faces blurred: {blurred_count}"
                )
            ),
            size_hint=(0.85, 0.4),
        )
        popup.open()


class PickblurApp(App):
    def build(self):
        sm = ScreenManager()
        sm.add_widget(PickerScreen(name="picker"))
        sm.add_widget(ReviewScreen(name="review"))
        return sm

    def output_dir(self) -> str:
        """Where blurred results get saved.

        On Android, app-private external storage is the only place we
        can reliably write to without extra runtime permissions -- the
        user can find it via a file manager, or (future improvement) we
        could add a Share-sheet button using plyer.share / androidstorage4kivy
        instead of just writing to a fixed folder.
        """
        if platform == "android":
            from android.storage import app_storage_path  # noqa: PLC0415

            base = app_storage_path()
        else:
            base = os.path.expanduser("~")
        return os.path.join(base, "pickblur_output", time.strftime("%Y%m%d_%H%M%S"))


if __name__ == "__main__":
    PickblurApp().run()
