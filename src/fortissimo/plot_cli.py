"""Command-line interface for ff-plot."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from fortissimo import __version__
from fortissimo.audio import Audio, read_wav
from fortissimo.plot import plot_spectrogram, plot_waveform
from fortissimo.stft import Stft, analyze, load_stft, resynthesize


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return run_plot(args.path, args.output, args.waveform, args.spectrogram)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ff-plot",
        description="Write waveform and spectrogram images from a WAV or analysis file.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"ff-plot {__version__}",
    )
    parser.add_argument("path", help="path to a mono WAV or analysis .npz file")
    parser.add_argument(
        "-o",
        "--output",
        help="output PNG path, or prefix when writing both plots",
    )
    parser.add_argument(
        "--waveform",
        action="store_true",
        help="write a waveform plot",
    )
    parser.add_argument(
        "--spectrogram",
        action="store_true",
        help="write a spectrogram image",
    )
    return parser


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
