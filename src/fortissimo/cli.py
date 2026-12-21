"""Command-line interface for fortissimo."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from fortissimo import __version__
from fortissimo.audio import Audio, read_wav, write_wav
from fortissimo.plot import plot_spectrogram, plot_waveform
from fortissimo.stft import (
    DEFAULT_FFT_SIZE,
    DEFAULT_HOP,
    Stft,
    analyze,
    load_stft,
    resynthesize,
    save_stft,
)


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
    if args.command == "resynth":
        return run_resynth(args.path, args.output)
    if args.command == "plot":
        return run_plot(args.path, args.output, args.waveform, args.spectrogram)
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

    resynth_parser = subparsers.add_parser(
        "resynth",
        help="rebuild a WAV file from STFT frames by inverse FFT and overlap-add",
    )
    resynth_parser.add_argument("path", help="path to an analysis .npz file")
    resynth_parser.add_argument(
        "-o",
        "--output",
        help="output WAV path (default: input name with .wav suffix)",
    )

    plot_parser = subparsers.add_parser(
        "plot",
        help="write a waveform and/or spectrogram image from a WAV or analysis file",
    )
    plot_parser.add_argument("path", help="path to a mono WAV or analysis .npz file")
    plot_parser.add_argument(
        "-o",
        "--output",
        help="output PNG path, or prefix when writing both plots",
    )
    plot_parser.add_argument(
        "--waveform",
        action="store_true",
        help="write a waveform plot",
    )
    plot_parser.add_argument(
        "--spectrogram",
        action="store_true",
        help="write a spectrogram image",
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


def run_resynth(path: str, output: str | None) -> int:
    try:
        stft = load_stft(path)
        audio = resynthesize(stft)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output_path = Path(output) if output else Path(path).with_suffix(".wav")
    write_wav(output_path, audio)
    print(f"samples: {audio.n_samples}")
    print(f"sample_rate: {audio.sample_rate}")
    print(f"wrote: {output_path}")
    return 0


def run_plot(
    path: str,
    output: str | None,
    waveform: bool,
    spectrogram: bool,
) -> int:
    want_waveform = waveform or not spectrogram
    want_spectrogram = spectrogram or not waveform
    source = Path(path)

    try:
        audio, stft = load_plot_source(source, want_waveform, want_spectrogram)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    try:
        written = write_plots(
            source,
            output,
            audio,
            stft,
            want_waveform,
            want_spectrogram,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    for item in written:
        print(f"wrote: {item}")
    return 0


def load_plot_source(
    source: Path,
    want_waveform: bool,
    want_spectrogram: bool,
) -> tuple[Audio | None, Stft | None]:
    suffix = source.suffix.lower()
    if suffix == ".npz":
        stft = load_stft(source)
        audio = resynthesize(stft) if want_waveform else None
        return audio, stft
    if suffix == ".wav":
        audio = read_wav(source)
        stft = analyze(audio) if want_spectrogram else None
        return audio, stft
    raise ValueError(f"expected a .wav or .npz file: {source}")


def write_plots(
    source: Path,
    output: str | None,
    audio: Audio | None,
    stft: Stft | None,
    want_waveform: bool,
    want_spectrogram: bool,
) -> list[Path]:
    written: list[Path] = []
    both = want_waveform and want_spectrogram
    if output and Path(output).suffix.lower() == ".png" and both:
        raise ValueError("use an output prefix, not a .png path, when writing both plots")

    if want_waveform:
        if audio is None:
            raise ValueError("waveform plot needs audio samples")
        waveform_path = plot_output_path(source, output, "waveform", both)
        written.append(plot_waveform(audio, waveform_path))
    if want_spectrogram:
        if stft is None:
            raise ValueError("spectrogram plot needs STFT frames")
        spectrogram_path = plot_output_path(source, output, "spectrogram", both)
        written.append(plot_spectrogram(stft, spectrogram_path))
    return written


def plot_output_path(
    source: Path,
    output: str | None,
    kind: str,
    both: bool,
) -> Path:
    if output is None:
        return source.with_name(f"{source.stem}-{kind}.png")
    output_path = Path(output)
    if both:
        return output_path.with_name(f"{output_path.name}-{kind}.png")
    if output_path.suffix.lower() == ".png":
        return output_path
    return output_path.with_suffix(".png")


if __name__ == "__main__":
    sys.exit(main())
