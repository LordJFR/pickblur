"""pickblur_launcher.py

A minimal graphical front-end for pickblur, meant to be packaged into a
standalone Windows .exe with PyInstaller (see build_exe.bat in this same
folder). Instead of opening a terminal and typing
``pickblur C:\\path\\to\\photos``, the user just runs the .exe, browses
to (or types) a folder, optionally sets an output folder and blur
strength, and clicks Start. From that point on it behaves exactly like
running the `pickblur` command from a terminal: the same review window
opens, with the same detection/draw/right-click-delete/save behavior.

Design note: pickblur's own GUI (PickBlurApp) creates and destroys its
own Tk() root window and runs its own mainloop(). Tkinter is not
thread-safe and really wants one root/mainloop alive at a time, so this
launcher deliberately does NOT try to keep its own window open while
pickblur runs. Instead: collect the user's choices, fully tear down the
launcher's Tk root, *then* hand off to pickblur.run_app() in the same
(main) thread. pickblur's own "Finish & Save All" dialog already tells
the user it's done, so the launcher doesn't need a second completion
dialog of its own.
"""
from __future__ import annotations

import os
import sys

import tkinter as tk
from tkinter import filedialog, messagebox

DEFAULT_STRENGTH = 35


class LauncherApp:
    """Collects input/output folder + blur strength, then exits.

    After ``LauncherApp()`` returns, check ``.confirmed``: if True, the
    caller should launch pickblur with ``.input_dir`` / ``.output_dir`` /
    ``.strength``. If False, the user closed the window without starting
    anything, and the caller should just exit quietly.
    """

    def __init__(self) -> None:
        self.confirmed = False
        self.input_dir: str = ""
        self.output_dir: str | None = None
        self.strength: int = DEFAULT_STRENGTH

        self.root = tk.Tk()
        self.root.title("pickblur")
        self.root.geometry("560x230")
        self.root.resizable(False, False)

        pad = {"padx": 10, "pady": 6}

        tk.Label(self.root, text="Photo folder:").grid(row=0, column=0, sticky="w", **pad)
        self.input_var = tk.StringVar()
        tk.Entry(self.root, textvariable=self.input_var, width=52).grid(
            row=0, column=1, **pad
        )
        tk.Button(self.root, text="Browse...", command=self._browse_input).grid(
            row=0, column=2, **pad
        )

        tk.Label(self.root, text="Output folder (optional):").grid(
            row=1, column=0, sticky="w", **pad
        )
        self.output_var = tk.StringVar()
        tk.Entry(self.root, textvariable=self.output_var, width=52).grid(
            row=1, column=1, **pad
        )
        tk.Button(self.root, text="Browse...", command=self._browse_output).grid(
            row=1, column=2, **pad
        )
        tk.Label(
            self.root,
            text="Leave blank to save to a 'blurred_images' subfolder automatically.",
            fg="#777777",
            font=("TkDefaultFont", 8),
        ).grid(row=2, column=1, sticky="w", padx=10)

        tk.Label(self.root, text="Blur strength:").grid(row=3, column=0, sticky="w", **pad)
        self.strength_var = tk.IntVar(value=DEFAULT_STRENGTH)
        tk.Spinbox(
            self.root, from_=5, to=151, increment=2, textvariable=self.strength_var, width=6
        ).grid(row=3, column=1, sticky="w", **pad)

        self.status_label = tk.Label(self.root, text="", fg="#c0392b")
        self.status_label.grid(row=4, column=0, columnspan=3, sticky="w", padx=10)

        tk.Button(self.root, text="Start", command=self._on_start, width=16).grid(
            row=5, column=1, pady=18
        )

        self.root.mainloop()

    def _browse_input(self) -> None:
        path = filedialog.askdirectory(title="Select the folder containing your photos")
        if path:
            self.input_var.set(path)

    def _browse_output(self) -> None:
        path = filedialog.askdirectory(title="Select where to save blurred photos (optional)")
        if path:
            self.output_var.set(path)

    def _on_start(self) -> None:
        input_dir = self.input_var.get().strip()
        if not input_dir:
            self.status_label.config(text="Please choose a photo folder first.")
            return
        if not os.path.isdir(input_dir):
            self.status_label.config(text="That folder doesn't exist. Please check the path.")
            return

        self.input_dir = input_dir
        self.output_dir = self.output_var.get().strip() or None
        self.strength = self.strength_var.get()
        self.confirmed = True
        self.root.destroy()


def main() -> int:
    launcher = LauncherApp()
    if not launcher.confirmed:
        return 0

    try:
        from pickblur import run_app

        run_app(
            input_dir=launcher.input_dir,
            output_dir=launcher.output_dir,
            strength=launcher.strength,
        )
    except Exception as exc:  # noqa: BLE001 - surface any failure to the user
        error_root = tk.Tk()
        error_root.withdraw()
        messagebox.showerror("pickblur", f"Something went wrong:\n\n{exc}")
        error_root.destroy()
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
