"""Command-line interface for pickblur."""
from __future__ import annotations

import argparse
import sys

from ._version import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pickblur",
        description=(
            "Interactively choose which faces to blur across a folder of "
            "images. Detected faces are shown in green; click a face to "
            "mark it for blurring (it turns red). Use Next/Previous to "
            "move through the folder, then Finish & Save to write the "
            "results."
        ),
    )
    parser.add_argument(
        "input_dir",
        help="Path to a folder containing images (.jpg, .png, .bmp, .webp, .tiff).",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        default=None,
        help="Where to save results. Defaults to <input_dir>/blurred_images.",
    )
    parser.add_argument(
        "-s",
        "--strength",
        type=int,
        default=35,
        help="Blur strength (higher = blurrier). Default: 35.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"pickblur {__version__}",
    )
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    from .gui import run_app

    try:
        run_app(
            input_dir=args.input_dir,
            output_dir=args.output_dir,
            strength=args.strength,
        )
    except FileNotFoundError as exc:
        print(f"pickblur: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
