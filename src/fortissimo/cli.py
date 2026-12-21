"""Command-line interface for fortissimo."""

import argparse
import sys
from collections.abc import Sequence

from fortissimo import __version__
from fortissimo.audio import read_wav


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "info":
        return run_info(args.path)
    parser.error(f"unknown command: {args.command}")
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fortissimo",
        description="Offline FFT analysis and resynthesis.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"fortissimo {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command")
    info_parser = subparsers.add_parser(
        "info",
        help="report sample rate, length, and peak amplitude of a mono WAV file",
    )
    info_parser.add_argument("path", help="path to a mono WAV file")
    return parser


def run_info(path: str) -> int:
    try:
        audio = read_wav(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"sample_rate: {audio.sample_rate}")
    print(f"samples: {audio.n_samples}")
    print(f"duration: {audio.duration:.6f} s")
    print(f"peak: {audio.peak:.6f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
