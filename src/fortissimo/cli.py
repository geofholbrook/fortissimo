"""Command-line interface for fortissimo."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from fortissimo import __version__
from fortissimo.additive import synthesize_tracks
from fortissimo.audio import Audio, read_wav, write_wav
from fortissimo.breakpoints import breakpoint_function, load_breakpoints
from fortissimo.f0 import average_f0, estimate_f0, median_f0, save_f0, voiced_frame_count
from fortissimo.modres import (
    DEFAULT_ITERATIONS,
    Resonance,
    analyze_modres,
    load_modres,
    save_modres,
)
from fortissimo.reson_synth import (
    DEFAULT_CUTOFF_DB,
    DEFAULT_MAX_DURATION,
    synthesize_resonances,
)
from fortissimo.notes import (
    DEFAULT_AMP_THRESHOLD_DB,
    Note,
    notes_from_tracks,
    save_chord,
    save_chord_seq,
    spectrum_notes,
)
from fortissimo.peaks import (
    DEFAULT_DEATH_DB,
    death_db_from_amp_threshold,
    find_peaks,
    save_peaks,
    spectral_peak_amplitude,
)
from fortissimo.tracks import (
    DEFAULT_MAX_PARTIALS,
    DEFAULT_MIN_LENGTH,
    Track,
    gain_tracks,
    keep_harmonics,
    load_tracks,
    save_tracks,
    stretch_tracks,
    stretched_time,
    track_harmonics,
    track_peaks,
    transpose_tracks,
)
from fortissimo.spectrum import (
    DEFAULT_GATE_DB,
    SpectrumPartial,
    analyze_spectrum,
    save_spectrum,
)
from fortissimo.splice import join_files, split_file, write_pcm
from fortissimo.stft import (
    DEFAULT_FA,
    DEFAULT_FFT_SIZE,
    DEFAULT_HOP,
    Stft,
    analysis_sizes,
    analyze,
    load_stft,
    resynthesize,
    save_stft,
    sine_magnitude_reference,
)
from fortissimo.transform import apply_filter, apply_gain, pitch_shift, time_stretch
from fortissimo.transients import (
    DEFAULT_KEEP_RATIO,
    DEFAULT_MIN_OFFSET,
    analyze_group_delay,
    detect_transients,
    detect_transients_from_audio,
    is_group_delay_file,
    load_group_delay,
    load_transients,
    save_group_delay,
    save_transients,
    select_transients,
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
    if args.command == "analyze-group-delay":
        return run_analyze_group_delay(args.path, args.output, args.fft_size, args.hop)
    if args.command == "transients":
        return run_transients(args)
    if args.command == "select-transients":
        return run_select_transients(args)
    if args.command == "resynth":
        return run_resynth(args.path, args.output)
    if args.command == "stretch":
        return run_transform(args, "stretch")
    if args.command == "shift":
        return run_transform(args, "shift")
    if args.command == "gain":
        return run_transform(args, "gain")
    if args.command == "filter":
        return run_transform(args, "filter")
    if args.command == "peaks":
        return run_peaks(args)
    if args.command == "spectrum":
        return run_spectrum(args)
    if args.command == "modres":
        return run_modres(args)
    if args.command == "reson-synth":
        return run_reson_synth(args)
    if args.command == "track":
        return run_track(args)
    if args.command == "notes":
        return run_notes(args)
    if args.command == "additive":
        return run_additive(args)
    if args.command == "f0":
        return run_f0(args)
    if args.command == "harmonic":
        return run_harmonic(args)
    if args.command == "edit":
        return run_edit(args)
    if args.command == "split":
        return run_split(args)
    if args.command == "join":
        return run_join(args)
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

    group_delay_parser = subparsers.add_parser(
        "analyze-group-delay",
        help="compute STFT magnitude, phase, and group delay for transient detection",
    )
    group_delay_parser.add_argument("path", help="path to a mono WAV file")
    group_delay_parser.add_argument(
        "-o",
        "--output",
        help="output .npz path (default: input name with .group-delay.npz suffix)",
    )
    group_delay_parser.add_argument(
        "--fft-size",
        type=int,
        default=DEFAULT_FFT_SIZE,
        help=f"FFT size (default: {DEFAULT_FFT_SIZE})",
    )
    group_delay_parser.add_argument(
        "--hop",
        type=int,
        help="hop size in samples (default: one eighth of the FFT size)",
    )

    transients_parser = subparsers.add_parser(
        "transients",
        help="detect attack transients and write time/strength pairs",
    )
    transients_parser.add_argument(
        "path",
        help="path to a mono WAV file or a group-delay .npz analysis",
    )
    transients_parser.add_argument("-o", "--output", help="output marker text path")
    transients_parser.add_argument(
        "--min-offset",
        type=float,
        default=DEFAULT_MIN_OFFSET,
        help=f"minimum time between markers in seconds (default: {DEFAULT_MIN_OFFSET:g})",
    )
    transients_parser.add_argument(
        "--fft-size",
        type=int,
        default=DEFAULT_FFT_SIZE,
        help=f"FFT size when the input is a WAV file (default: {DEFAULT_FFT_SIZE})",
    )
    transients_parser.add_argument(
        "--hop",
        type=int,
        help="hop size in samples when the input is a WAV file",
    )

    select_parser = subparsers.add_parser(
        "select-transients",
        help="keep the strongest fraction of time/strength transient pairs",
    )
    select_parser.add_argument("path", help="path to a transients text file")
    select_parser.add_argument("-o", "--output", help="output marker text path")
    select_parser.add_argument(
        "--keep-ratio",
        type=float,
        default=DEFAULT_KEEP_RATIO,
        help=f"fraction of the strongest markers to keep, from 0 to 1 (default: {DEFAULT_KEEP_RATIO:g})",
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

    stretch_parser = subparsers.add_parser(
        "stretch",
        help="time-stretch a WAV or tracks file without changing pitch",
    )
    add_transform_arguments(stretch_parser, value_name="factor")

    shift_parser = subparsers.add_parser(
        "shift",
        help="pitch-shift a WAV or tracks file without changing duration",
    )
    add_transform_arguments(shift_parser, value_name="ratio")

    gain_parser = subparsers.add_parser(
        "gain",
        help="apply a constant or breakpoint gain envelope",
    )
    add_transform_arguments(gain_parser, value_name="factor")

    filter_parser = subparsers.add_parser(
        "filter",
        help="apply a frequency-domain filter from frequency/gain breakpoints",
    )
    filter_parser.add_argument("path", help="path to a mono WAV file")
    filter_parser.add_argument(
        "-o",
        "--output",
        help="output WAV path (default: input name with transform suffix)",
    )
    filter_parser.add_argument(
        "--breakpoints",
        required=True,
        help="breakpoint file of frequency_hz gain pairs",
    )

    peaks_parser = subparsers.add_parser(
        "peaks",
        help="find interpolated spectral peaks and write a readable text file",
    )
    peaks_parser.add_argument("path", help="path to a mono WAV file")
    peaks_parser.add_argument("-o", "--output", help="output peaks text path")
    peaks_parser.add_argument(
        "--threshold",
        type=float,
        default=0.01,
        help="peak threshold as a fraction of each frame maximum (default: 0.01)",
    )

    spectrum_parser = subparsers.add_parser(
        "spectrum",
        help="find salient frequencies and amplitudes from a gated mean spectrum",
    )
    spectrum_parser.add_argument("path", help="path to a mono WAV file")
    spectrum_parser.add_argument("-o", "--output", help="output spectrum text or .omi path")
    spectrum_parser.add_argument(
        "--format",
        choices=("text", "om-chord"),
        default="text",
        help="output format: text partials, or an OpenMusic chord (default: text)",
    )
    add_spectrum_arguments(spectrum_parser)

    modres_parser = subparsers.add_parser(
        "modres",
        help="estimate a resonance model of frequencies, amplitudes, and bandwidths",
    )
    modres_parser.add_argument("path", help="path to a mono WAV file")
    modres_parser.add_argument("-o", "--output", help="output resonance-model text path")
    add_spectrum_arguments(modres_parser, include_gate=False)
    modres_parser.add_argument(
        "--iterations",
        type=int,
        default=DEFAULT_ITERATIONS,
        help=f"analysis passes with growing windows (default: {DEFAULT_ITERATIONS})",
    )

    reson_parser = subparsers.add_parser(
        "reson-synth",
        help="resynthesize a resonance model from an initial impulse",
    )
    reson_parser.add_argument("path", help="path to a resonance-model text file")
    reson_parser.add_argument("-o", "--output", help="output WAV path")
    reson_parser.add_argument(
        "--cutoff-db",
        type=float,
        default=DEFAULT_CUTOFF_DB,
        help=(
            "end the file after the decay falls this many dB below the peak "
            f"(default: {DEFAULT_CUTOFF_DB:g})"
        ),
    )
    reson_parser.add_argument(
        "--max-duration",
        type=float,
        default=DEFAULT_MAX_DURATION,
        help=f"longest output in seconds (default: {DEFAULT_MAX_DURATION:g})",
    )
    reson_parser.add_argument(
        "--sample-rate",
        type=int,
        help="sample rate override; default is the rate in the model file",
    )
    reson_parser.add_argument(
        "--impulse",
        type=float,
        default=1.0,
        help="impulse amplitude (default: 1)",
    )

    track_parser = subparsers.add_parser(
        "track",
        help="connect peaks into partial tracks and write a readable text file",
    )
    track_parser.add_argument("path", help="path to a mono WAV file")
    track_parser.add_argument("-o", "--output", help="output tracks text path")
    add_partial_arguments(track_parser)

    notes_parser = subparsers.add_parser(
        "notes",
        help="turn partial tracks into an OpenMusic chord-seq file",
    )
    notes_parser.add_argument("path", help="path to a mono WAV file")
    notes_parser.add_argument("-o", "--output", help="output OpenMusic .omi path")
    add_partial_arguments(
        notes_parser,
        death_help=(
            "peak floor in dB relative to a full-scale sine "
            "(default: derived from --amp-threshold, 20 dB below it)"
        ),
    )
    notes_parser.add_argument(
        "--amp-threshold",
        type=float,
        default=None,
        help=(
            "keep partials within this many dB of the loudest peak; "
            "birth uses this floor and death sits 20 dB below it "
            f"(default: {DEFAULT_AMP_THRESHOLD_DB:g} unless --density is set)"
        ),
    )
    notes_parser.add_argument(
        "--density",
        type=float,
        help="average notes per second over the whole file",
    )

    additive_parser = subparsers.add_parser(
        "additive",
        help="synthesize a WAV file of sine waves from a tracks text file",
    )
    additive_parser.add_argument("path", help="path to a tracks text file")
    additive_parser.add_argument("-o", "--output", help="output WAV path")

    f0_parser = subparsers.add_parser(
        "f0",
        help="estimate fundamental frequency and write a breakpoint file",
    )
    f0_parser.add_argument("path", help="path to a mono WAV file")
    f0_parser.add_argument("-o", "--output", help="output f0 text path")

    harmonic_parser = subparsers.add_parser(
        "harmonic",
        help="track harmonic partials using an f0 curve",
    )
    harmonic_parser.add_argument("path", help="path to a mono WAV file")
    harmonic_parser.add_argument("-o", "--output", help="output tracks text path")
    harmonic_parser.add_argument(
        "--harmonics",
        type=int,
        default=8,
        help="number of harmonics to track (default: 8)",
    )

    edit_parser = subparsers.add_parser(
        "edit",
        help="edit partial tracks and resynthesize by additive synthesis",
    )
    edit_parser.add_argument("path", help="path to a tracks text file")
    edit_parser.add_argument("-o", "--output", help="output WAV path")
    edit_parser.add_argument(
        "--keep-harmonics",
        type=int,
        help="keep only harmonics 1 through N",
    )
    edit_parser.add_argument(
        "--transpose",
        type=float,
        default=1.0,
        help="multiply partial frequencies by this ratio (default: 1)",
    )
    edit_parser.add_argument(
        "--stretch",
        type=float,
        default=1.0,
        help="stretch track times by this factor (default: 1)",
    )

    split_parser = subparsers.add_parser(
        "split",
        help="cut a PCM WAV file at given times into numbered files",
    )
    split_parser.add_argument("path", help="path to a WAV file")
    split_parser.add_argument(
        "-o",
        "--output",
        help=(
            "base output WAV path; out.wav writes out-001.wav, out-002.wav, and so on "
            "(default: input name with -split suffix)"
        ),
    )
    split_parser.add_argument(
        "--times",
        type=parse_times,
        required=True,
        help="times to cut at in ms, separated by commas",
    )

    join_parser = subparsers.add_parser(
        "join",
        help="join PCM WAV files into one, end to end or at given times",
    )
    join_parser.add_argument("paths", nargs="+", help="paths to WAV files of the same format")
    join_parser.add_argument(
        "-o",
        "--output",
        help="output WAV path (default: first input name with -join suffix)",
    )
    join_parser.add_argument(
        "--times",
        type=parse_times,
        help="start of each file in ms, separated by commas; overlapping files are mixed",
    )
    return parser


def parse_times(text: str) -> list[float]:
    try:
        return [float(item) for item in text.split(",")]
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected times such as 0,1000 but got {text!r}") from None


def add_spectrum_arguments(
    parser: argparse.ArgumentParser,
    include_gate: bool = True,
) -> None:
    parser.add_argument(
        "--fa",
        type=float,
        default=DEFAULT_FA,
        help=f"minimum partial spacing in Hz, which sets the window size (default: {DEFAULT_FA:g})",
    )
    parser.add_argument(
        "--amp-threshold",
        type=float,
        default=DEFAULT_AMP_THRESHOLD_DB,
        help=(
            "keep partials within this many dB of the loudest peak "
            f"(default: {DEFAULT_AMP_THRESHOLD_DB:g})"
        ),
    )
    parser.add_argument(
        "--max-partials",
        type=int,
        default=DEFAULT_MAX_PARTIALS,
        help=f"loudest partials kept in the result (default: {DEFAULT_MAX_PARTIALS})",
    )
    if include_gate:
        parser.add_argument(
            "--gate-db",
            type=float,
            default=DEFAULT_GATE_DB,
            help=(
                "keep frames within this many dB of the loudest frame "
                f"(default: {DEFAULT_GATE_DB:g})"
            ),
        )
        parser.add_argument(
            "--fft-size",
            type=int,
            help="FFT size override; default is the next power of two above twice the analysis window",
        )
        parser.add_argument(
            "--hop",
            type=int,
            help="hop size in samples; default is one eighth of the analysis window",
        )


def add_partial_arguments(
    parser: argparse.ArgumentParser,
    death_help: str | None = None,
) -> None:
    parser.add_argument(
        "--fa",
        type=float,
        default=DEFAULT_FA,
        help=f"minimum partial spacing in Hz, which sets the window and FFT size (default: {DEFAULT_FA:g})",
    )
    parser.add_argument(
        "--death-db",
        type=float,
        default=None,
        help=death_help
        or f"peak floor in dB relative to a full-scale sine (default: {DEFAULT_DEATH_DB:g})",
    )
    parser.add_argument(
        "--max-partials",
        type=int,
        default=DEFAULT_MAX_PARTIALS,
        help=f"loudest partials kept in each frame (default: {DEFAULT_MAX_PARTIALS})",
    )
    parser.add_argument(
        "--min-length",
        type=float,
        default=DEFAULT_MIN_LENGTH,
        help=f"drop tracks shorter than this many seconds (default: {DEFAULT_MIN_LENGTH:g})",
    )
    parser.add_argument(
        "--fft-size",
        type=int,
        help="FFT size override; default is the next power of two above twice the analysis window",
    )
    parser.add_argument(
        "--hop",
        type=int,
        help="hop size in samples; default is one eighth of the analysis window",
    )


def add_transform_arguments(parser: argparse.ArgumentParser, value_name: str) -> None:
    parser.add_argument("path", help="path to a mono WAV file, or a tracks .txt file")
    parser.add_argument(
        "-o",
        "--output",
        help=(
            "output path, a WAV file or a tracks file like the input "
            "(default: input name with transform suffix)"
        ),
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        f"--{value_name}",
        type=float,
        help=f"constant {value_name}",
    )
    group.add_argument(
        "--breakpoints",
        help="breakpoint file of time value pairs",
    )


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


def run_split(args: argparse.Namespace) -> int:
    try:
        pieces = split_file(args.path, args.times)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    source = Path(args.path)
    base = Path(args.output) if args.output else source.with_name(f"{source.stem}-split.wav")
    print(f"pieces: {len(pieces)}")
    for number, piece in enumerate(pieces, start=1):
        output_path = base.with_name(f"{base.stem}-{number:03d}.wav")
        write_pcm(output_path, piece)
        print(f"wrote: {output_path}")
    return 0


def run_join(args: argparse.Namespace) -> int:
    try:
        sound, onsets = join_files(args.paths, args.times)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    source = Path(args.paths[0])
    output_path = Path(args.output) if args.output else source.with_name(f"{source.stem}-join.wav")
    write_pcm(output_path, sound)
    print(f"sample_rate: {sound.sample_rate}")
    print(f"samples: {sound.n_frames}")
    print("onsets:", *onsets)
    print(f"wrote: {output_path}")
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


def run_analyze_group_delay(
    path: str,
    output: str | None,
    fft_size: int,
    hop: int | None,
) -> int:
    try:
        audio = read_wav(path)
        analysis = analyze_group_delay(audio, fft_size=fft_size, hop=hop)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output_path = Path(output) if output else Path(path).with_suffix(".group-delay.npz")
    save_group_delay(output_path, analysis)
    print(f"frames: {analysis.n_frames}")
    print(f"bins: {analysis.n_bins}")
    print(f"fft_size: {analysis.fft_size}")
    print(f"hop: {analysis.hop}")
    print(f"wrote: {output_path}")
    return 0


def run_transients(args: argparse.Namespace) -> int:
    try:
        pairs = transient_pairs(args)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    source = Path(args.path)
    output_path = Path(args.output) if args.output else source.with_suffix(".transients.txt")
    save_transients(output_path, pairs)
    print(f"transients: {len(pairs)}")
    print(f"wrote: {output_path}")
    return 0


def transient_pairs(args: argparse.Namespace) -> np.ndarray:
    if is_group_delay_file(args.path):
        analysis = load_group_delay(args.path)
        return detect_transients(analysis, min_offset=args.min_offset)
    audio = read_wav(args.path)
    return detect_transients_from_audio(
        audio,
        min_offset=args.min_offset,
        fft_size=args.fft_size,
        hop=args.hop,
    )


def run_select_transients(args: argparse.Namespace) -> int:
    try:
        pairs = select_transients(load_transients(args.path), keep_ratio=args.keep_ratio)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    source = Path(args.path)
    output_path = (
        Path(args.output) if args.output else source.with_name(f"{source.stem}-selected.txt")
    )
    save_transients(output_path, pairs)
    print(f"transients: {len(pairs)}")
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


def run_transform(args: argparse.Namespace, kind: str) -> int:
    if kind in ("stretch", "shift", "gain") and Path(args.path).suffix.lower() == ".txt":
        return run_track_transform(args, kind)
    try:
        audio = read_wav(args.path)
        curve = transform_curve(args, kind)
        if kind == "stretch":
            transformed = time_stretch(audio, curve)
        elif kind == "shift":
            transformed = pitch_shift(audio, curve)
        elif kind == "gain":
            transformed = apply_gain(audio, curve)
        elif kind == "filter":
            transformed = apply_filter(audio, curve)
        else:
            raise ValueError(f"unknown transform: {kind}")
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output_path = Path(args.output) if args.output else Path(args.path).with_name(
        f"{Path(args.path).stem}-{kind}.wav"
    )
    write_wav(output_path, transformed)
    print(f"samples: {transformed.n_samples}")
    print(f"duration: {transformed.duration:.6f} s")
    print(f"wrote: {output_path}")
    return 0


def run_track_transform(args: argparse.Namespace, kind: str) -> int:
    """Transform a tracks file and write another tracks file."""
    try:
        tracks, sample_rate, n_samples = load_tracks(args.path)
        if not tracks:
            raise ValueError(f"no tracks in {args.path}")
        curve = transform_curve(args, kind)
        if kind == "stretch":
            tracks = stretch_tracks(tracks, curve)
            duration = n_samples / sample_rate
            n_samples = int(round(stretched_time(curve, duration)(duration) * sample_rate))
        elif kind == "shift":
            tracks = transpose_tracks(tracks, curve)
        else:
            tracks = gain_tracks(tracks, curve)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output_path = Path(args.output) if args.output else Path(args.path).with_name(
        f"{Path(args.path).stem}-{kind}.txt"
    )
    save_tracks(output_path, tracks, sample_rate, n_samples)
    print(f"tracks: {len(tracks)}")
    print(f"duration: {n_samples / sample_rate:.6f} s")
    print(f"wrote: {output_path}")
    return 0


def transform_curve(args: argparse.Namespace, kind: str):
    if getattr(args, "breakpoints", None):
        times, values = load_breakpoints(args.breakpoints)
        return breakpoint_function(times, values)
    if kind == "shift":
        return float(args.ratio)
    return float(args.factor)


def run_peaks(args: argparse.Namespace) -> int:
    try:
        audio = read_wav(args.path)
        frames = find_peaks(analyze(audio), threshold=args.threshold)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output_path = Path(args.output) if args.output else Path(args.path).with_suffix(".peaks.txt")
    save_peaks(output_path, frames, audio.sample_rate)
    peak_count = sum(len(frame) for frame in frames)
    print(f"frames: {len(frames)}")
    print(f"peaks: {peak_count}")
    print(f"wrote: {output_path}")
    return 0


def run_spectrum(args: argparse.Namespace) -> int:
    try:
        audio = read_wav(args.path)
        partials = analyze_spectrum(
            audio,
            fa=args.fa,
            amp_threshold_db=args.amp_threshold,
            gate_db=args.gate_db,
            max_partials=args.max_partials,
            fft_size=args.fft_size,
            hop=args.hop,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.format == "om-chord":
        output_path = Path(args.output) if args.output else Path(args.path).with_suffix(".omi")
        save_chord(
            output_path,
            spectrum_notes(
                [partial.frequency for partial in partials],
                [partial.amplitude for partial in partials],
            ),
        )
    else:
        output_path = Path(args.output) if args.output else Path(args.path).with_suffix(".spectrum.txt")
        save_spectrum(output_path, partials, audio.sample_rate)
    print(f"partials: {len(partials)}")
    print_spectrum_summary(partials)
    print(f"wrote: {output_path}")
    return 0


def run_modres(args: argparse.Namespace) -> int:
    try:
        audio = read_wav(args.path)
        resonances = analyze_modres(
            audio,
            fa=args.fa,
            amp_threshold_db=args.amp_threshold,
            max_partials=args.max_partials,
            iterations=args.iterations,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output_path = Path(args.output) if args.output else Path(args.path).with_suffix(".modres.txt")
    save_modres(output_path, resonances, audio.sample_rate)
    print(f"resonances: {len(resonances)}")
    print_modres_summary(resonances)
    print(f"wrote: {output_path}")
    return 0


def print_spectrum_summary(partials: list[SpectrumPartial]) -> None:
    ranked = sorted(partials, key=lambda partial: partial.amplitude, reverse=True)[:8]
    for partial in ranked:
        print(f"partial: frequency={partial.frequency:.3f} Hz amplitude={partial.amplitude:.6f}")


def print_modres_summary(resonances: list[Resonance]) -> None:
    ranked = sorted(resonances, key=lambda resonance: resonance.amplitude, reverse=True)[:8]
    for resonance in ranked:
        print(
            f"resonance: frequency={resonance.frequency:.3f} Hz "
            f"amplitude={resonance.amplitude:.6f} bandwidth={resonance.bandwidth:.3f} Hz"
        )


def run_reson_synth(args: argparse.Namespace) -> int:
    try:
        resonances, sample_rate = load_modres(args.path)
        if args.sample_rate is not None:
            sample_rate = args.sample_rate
        audio = synthesize_resonances(
            resonances,
            sample_rate,
            cutoff_db=args.cutoff_db,
            max_duration=args.max_duration,
            impulse=args.impulse,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output_path = Path(args.output) if args.output else Path(args.path).with_suffix(".wav")
    write_wav(output_path, audio)
    print(f"resonances: {len(resonances)}")
    print(f"samples: {audio.n_samples}")
    print(f"duration: {audio.duration:.6f} s")
    print(f"peak: {audio.peak:.6f}")
    print(f"wrote: {output_path}")
    return 0


def run_track(args: argparse.Namespace) -> int:
    try:
        audio = read_wav(args.path)
        tracks = partial_tracks(audio, args)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output_path = Path(args.output) if args.output else Path(args.path).with_suffix(".tracks.txt")
    save_tracks(output_path, tracks, audio.sample_rate, audio.n_samples)
    print_track_summary(tracks)
    print(f"wrote: {output_path}")
    return 0


def run_notes(args: argparse.Namespace) -> int:
    try:
        audio = read_wav(args.path)
        stft = partial_stft(audio, args)
        amp_threshold_db, density = notes_thinning(args)
        tracks = partial_tracks(audio, args, stft, amp_threshold_db=amp_threshold_db)
        notes = notes_from_tracks(
            tracks,
            hop_seconds=stft.hop / audio.sample_rate,
            file_duration=audio.duration,
            amp_threshold_db=amp_threshold_db,
            density=density,
        )
        output_path = Path(args.output) if args.output else Path(args.path).with_suffix(".omi")
        save_chord_seq(output_path, notes)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print_note_summary(notes, audio.duration)
    print(f"wrote: {output_path}")
    return 0


def partial_stft(audio: Audio, args: argparse.Namespace) -> Stft:
    window_size, fft_size, hop = analysis_sizes(audio.sample_rate, args.fa)
    if args.fft_size is not None:
        fft_size = args.fft_size
    if args.hop is not None:
        hop = args.hop
    return analyze(
        audio,
        fft_size=fft_size,
        hop=hop,
        window_size=window_size,
        window_name="blackman",
    )


def partial_tracks(
    audio: Audio,
    args: argparse.Namespace,
    stft: Stft | None = None,
    amp_threshold_db: float | None = None,
) -> list[Track]:
    if stft is None:
        stft = partial_stft(audio, args)
    window_size, _fft_size, _hop = analysis_sizes(audio.sample_rate, args.fa)
    reference = sine_magnitude_reference(window_size, "blackman")
    file_peak = spectral_peak_amplitude(stft)
    death_db = partial_death_db(args.death_db, file_peak, reference, amp_threshold_db)
    frames = find_peaks(
        stft,
        max_partials=args.max_partials,
        death_db=death_db,
        reference=reference,
        main_lobe=True,
    )
    frame_maxima = [float(np.max(frame)) for frame in stft.magnitude]
    return track_peaks(
        frames,
        min_length=args.min_length,
        frame_maxima=frame_maxima,
        reference=reference,
        file_peak=file_peak if amp_threshold_db is not None else None,
        amp_threshold_db=amp_threshold_db,
    )


def partial_death_db(
    death_db: float | None,
    file_peak: float,
    reference: float,
    amp_threshold_db: float | None,
) -> float:
    if death_db is not None:
        return death_db
    if amp_threshold_db is not None and file_peak > 0.0 and reference > 0.0:
        return death_db_from_amp_threshold(file_peak, reference, amp_threshold_db)
    return DEFAULT_DEATH_DB


def notes_thinning(args: argparse.Namespace) -> tuple[float | None, float | None]:
    density = args.density
    if args.amp_threshold is not None:
        return args.amp_threshold, density
    if density is not None:
        return None, density
    return DEFAULT_AMP_THRESHOLD_DB, None


def print_note_summary(notes: list[Note], duration: float) -> None:
    print(f"notes: {len(notes)}")
    print(f"duration: {duration:.6f} s")
    if duration > 0.0:
        print(f"density: {len(notes) / duration:.3f} notes/s")
    if notes:
        midics = [note.midic for note in notes]
        print(f"midic_min: {min(midics)}")
        print(f"midic_max: {max(midics)}")


def run_additive(args: argparse.Namespace) -> int:
    try:
        tracks, sample_rate, n_samples = load_tracks(args.path)
        audio = synthesize_tracks(tracks, sample_rate, n_samples)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output_path = Path(args.output) if args.output else Path(args.path).with_suffix(".wav")
    write_wav(output_path, audio)
    print(f"samples: {audio.n_samples}")
    print(f"duration: {audio.duration:.6f} s")
    print(f"wrote: {output_path}")
    return 0


def run_f0(args: argparse.Namespace) -> int:
    try:
        audio = read_wav(args.path)
        times, values = estimate_f0(audio)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output_path = Path(args.output) if args.output else Path(args.path).with_suffix(".f0.txt")
    save_f0(output_path, times, values)
    print(f"average_f0: {average_f0(values):.3f} Hz")
    print(f"median_f0: {median_f0(values):.3f} Hz")
    print(f"voiced_frames: {voiced_frame_count(values)}")
    print(f"frames: {len(values)}")
    print(f"wrote: {output_path}")
    return 0


def run_harmonic(args: argparse.Namespace) -> int:
    try:
        audio = read_wav(args.path)
        times, values = estimate_f0(audio)
        tracks = track_harmonics(
            find_peaks(analyze(audio)),
            times,
            values,
            n_harmonics=args.harmonics,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output_path = Path(args.output) if args.output else Path(args.path).with_suffix(".harmonic.txt")
    save_tracks(output_path, tracks, audio.sample_rate, audio.n_samples)
    print(f"average_f0: {average_f0(values):.3f} Hz")
    print(f"median_f0: {median_f0(values):.3f} Hz")
    print_track_summary(tracks)
    print(f"wrote: {output_path}")
    return 0


def run_edit(args: argparse.Namespace) -> int:
    try:
        tracks, sample_rate, n_samples = load_tracks(args.path)
        if args.keep_harmonics is not None:
            tracks = keep_harmonics(tracks, args.keep_harmonics)
        if args.transpose != 1.0:
            tracks = transpose_tracks(tracks, args.transpose)
        if args.stretch != 1.0:
            tracks = stretch_tracks(tracks, args.stretch)
            n_samples = int(round(n_samples * args.stretch))
        audio = synthesize_tracks(tracks, sample_rate, n_samples)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output_path = Path(args.output) if args.output else Path(args.path).with_suffix(".edit.wav")
    write_wav(output_path, audio)
    print(f"tracks: {len(tracks)}")
    print(f"samples: {audio.n_samples}")
    print(f"duration: {audio.duration:.6f} s")
    print(f"wrote: {output_path}")
    return 0


def print_track_summary(tracks: list[Track]) -> None:
    print(f"tracks: {len(tracks)}")
    ranked = sorted(tracks, key=lambda track: track.duration, reverse=True)[:8]
    for track in ranked:
        frequencies = sorted(point.frequency for point in track.points)
        median_hz = frequencies[len(frequencies) // 2]
        print(
            f"track {track.track_id}: harmonic={track.harmonic} "
            f"duration={track.duration:.3f} s median_hz={median_hz:.3f}"
        )


if __name__ == "__main__":
    sys.exit(main())
