"""Command-line interface for the experimental notes GUI."""

import argparse
import sys
from collections.abc import Sequence

from fortissimo import __version__
from fortissimo.audio import read_wav


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        audio = read_wav(args.path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    select_interactive_backend()
    from fortissimo.gui import run_gui

    run_gui(audio, args.path)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ff-gui",
        description="Open an experimental notes analysis window for a mono WAV file.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"ff-gui {__version__}",
    )
    parser.add_argument("path", help="path to a mono WAV file")
    return parser


def select_interactive_backend() -> None:
    import matplotlib

    for backend in ("MacOSX", "TkAgg", "QtAgg"):
        try:
            matplotlib.use(backend, force=True)
            return
        except Exception:
            continue


if __name__ == "__main__":
    sys.exit(main())
