"""Command-line interface for fortissimo."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from fortissimo import __version__
from fortissimo.audio import read_wav
from fortissimo.stft import DEFAULT_FFT_SIZE, DEFAULT_HOP, analyze, save_stft


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "info":
        return run_info(args.path)
    if args.command == "analyze":
        return run_analyze(args.path, args.output, args.fft_size, args.hop)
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

    analyze_parser = subparsers.add_parser(
        "analyze",
        help="compute STFT magnitude and phase frames from a mono WAV file",
    )
    analyze_parser.add_argument("path", help="path to a mono WAV file")
    analyze_parser.add_argument(
        "-o",
        "--output",
        help="output .npz path (default: input name with .npz suffix)",
    )
    analyze_parser.add_argument(
        "--fft-size",
        type=int,
        default=DEFAULT_FFT_SIZE,
        help=f"FFT size (default: {DEFAULT_FFT_SIZE})",
    )
    analyze_parser.add_argument(
        "--hop",
        type=int,
        default=DEFAULT_HOP,
        help=f"hop size in samples (default: {DEFAULT_HOP})",
    )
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


def run_analyze(
    path: str,
    output: str | None,
    fft_size: int,
    hop: int,
) -> int:
    try:
        audio = read_wav(path)
        stft = analyze(audio, fft_size=fft_size, hop=hop)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output_path = Path(output) if output else Path(path).with_suffix(".npz")
    save_stft(output_path, stft)
    print(f"frames: {stft.n_frames}")
    print(f"bins: {stft.n_bins}")
    print(f"fft_size: {stft.fft_size}")
    print(f"hop: {stft.hop}")
    print(f"wrote: {output_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
