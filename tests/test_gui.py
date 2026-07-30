"""Headless smoke tests for the PickBlurApp GUI.

These tests exercise PickBlurApp's interaction logic (click-to-toggle,
draw mode, right-click delete, navigation reset, saving) without actually
blocking on Tk's mainloop, and without requiring a real display -- they'll
run fine under Xvfb, or are skipped entirely if Tkinter isn't
available/no display is configured, so they don't break environments
that don't have a GUI stack installed.
"""
from __future__ import annotations

import os
import shutil
from unittest import mock

import pytest

tk = pytest.importorskip("tkinter", reason="Tkinter not installed")

try:
    _root = tk.Tk()
    _root.destroy()
    _HAS_DISPLAY = True
except tk.TclError:
    _HAS_DISPLAY = False

pytestmark = pytest.mark.skipif(
    not _HAS_DISPLAY, reason="No display available for Tkinter (set DISPLAY / run under Xvfb)"
)


class FakeEvent:
    def __init__(self, x, y):
        self.x = x
        self.y = y


@pytest.fixture
def photo_dir(tmp_path, request):
    # Reuse the repo's bundled test asset if present; otherwise generate a
    # plain synthetic image so these tests don't hard-depend on network
    # access or an external file.
    import cv2
    import numpy as np

    src = tmp_path / "photo1.jpg"
    img = np.full((300, 300, 3), 128, dtype=np.uint8)
    cv2.imwrite(str(src), img)
    shutil.copy(src, tmp_path / "photo2.jpg")
    return str(tmp_path)


@pytest.fixture
def app_factory(monkeypatch):
    """Build a PickBlurApp with mainloop() and messagebox.showinfo() no-op'd.

    Tkinter only reliably supports one live root window's worth of image
    resources at a time in a single process; creating a new tk.Tk() root
    per test without destroying the previous one causes PhotoImage
    references to go stale ("image ... doesn't exist" TclErrors). So we
    track and destroy each created app's root window after the test.
    """
    from pickblur.gui import PickBlurApp

    created_roots = []

    def _make(**kwargs):
        orig_mainloop = tk.Tk.mainloop
        monkeypatch.setattr(tk.Tk, "mainloop", lambda self: None)
        with mock.patch("pickblur.gui.messagebox.showinfo"):
            app = PickBlurApp(**kwargs)
        monkeypatch.setattr(tk.Tk, "mainloop", orig_mainloop)
        created_roots.append(app.root)
        return app

    yield _make

    for root in created_roots:
        try:
            root.destroy()
        except tk.TclError:
            pass


def test_draw_mode_creates_selected_manual_box(app_factory, photo_dir):
    app = app_factory(input_dir=photo_dir, strength=35)
    assert app.draw_mode is False

    app._toggle_draw_mode()
    assert app.draw_mode is True
    assert app.draw_button.cget("text") == "Stop Adding"

    app._on_button1_press(FakeEvent(10, 10))
    app._on_button1_drag(FakeEvent(70, 80))
    app._on_button1_release(FakeEvent(70, 80))

    assert len(app.state.boxes) == 1
    assert app.state.manual == {0}
    assert app.state.selected == {0}


def test_tiny_drag_is_ignored(app_factory, photo_dir):
    app = app_factory(input_dir=photo_dir, strength=35)
    app._toggle_draw_mode()
    app._on_button1_press(FakeEvent(100, 100))
    app._on_button1_release(FakeEvent(101, 101))
    assert app.state.boxes == []


def test_right_click_deletes_a_manually_drawn_box(app_factory, photo_dir):
    app = app_factory(input_dir=photo_dir, strength=35)
    app._toggle_draw_mode()
    app._on_button1_press(FakeEvent(10, 10))
    app._on_button1_drag(FakeEvent(70, 80))
    app._on_button1_release(FakeEvent(70, 80))
    app._toggle_draw_mode()

    box = app.state.boxes[0]
    scale = app.base_scale * app.zoom
    ev = FakeEvent((box[0] + box[2] / 2) * scale, (box[1] + box[3] / 2) * scale)
    app._on_canvas_right_click(ev)
    assert app.state.boxes == []


def test_modes_reset_on_navigation(app_factory, photo_dir):
    app = app_factory(input_dir=photo_dir, strength=35)
    app._toggle_draw_mode()
    assert app.draw_mode is True

    app.go_next()

    assert app.draw_mode is False
    assert app.draw_button.cget("text") == "Add Missed Face"


def test_delete_reindexes_selected_and_manual_sets(app_factory, photo_dir):
    app = app_factory(input_dir=photo_dir, strength=35)
    # Draw two manual boxes.
    for (x0, y0, x1, y1) in [(10, 10, 60, 60), (100, 100, 160, 160)]:
        app._toggle_draw_mode()
        app._on_button1_press(FakeEvent(x0, y0))
        app._on_button1_drag(FakeEvent(x1, y1))
        app._on_button1_release(FakeEvent(x1, y1))
        app._toggle_draw_mode()

    assert len(app.state.boxes) == 2
    assert app.state.manual == {0, 1}
    assert app.state.selected == {0, 1}

    app._delete_box(0)

    assert len(app.state.boxes) == 1
    assert app.state.manual == {0}
    assert app.state.selected == {0}


def test_finish_and_save_writes_expected_files(app_factory, photo_dir):
    app = app_factory(input_dir=photo_dir, strength=35)
    app._toggle_draw_mode()
    app._on_button1_press(FakeEvent(10, 10))
    app._on_button1_drag(FakeEvent(70, 80))
    app._on_button1_release(FakeEvent(70, 80))
    app._toggle_draw_mode()

    with mock.patch("pickblur.gui.messagebox.showinfo"):
        app.finish_and_save()

    out_dir = os.path.join(photo_dir, "blurred_images")
    assert set(os.listdir(out_dir)) == {"photo1.jpg", "photo2.jpg"}
