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
from fortissimo.notes import DEFAULT_AMP_THRESHOLD_DB, Note, notes_from_tracks, save_chord_seq
from fortissimo.peaks import DEFAULT_DEATH_DB, find_peaks, save_peaks
from fortissimo.plot import plot_spectrogram, plot_waveform
from fortissimo.tracks import (
    DEFAULT_MAX_PARTIALS,
    DEFAULT_MIN_LENGTH,
    Track,
    keep_harmonics,
    load_tracks,
    save_tracks,
    stretch_tracks,
    track_harmonics,
    track_peaks,
    transpose_tracks,
)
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

    stretch_parser = subparsers.add_parser(
        "stretch",
        help="time-stretch a WAV file without changing pitch",
    )
    add_transform_arguments(stretch_parser, value_name="factor")

    shift_parser = subparsers.add_parser(
        "shift",
        help="pitch-shift a WAV file without changing duration",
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
    add_partial_arguments(notes_parser)
    notes_parser.add_argument(
        "--amp-threshold",
        type=float,
        default=None,
        help=(
            "drop notes quieter than this many dB below the loudest partial "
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
        help="synthesize a WAV file from a tracks text file",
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
    return parser


def add_partial_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--fa",
        type=float,
        default=DEFAULT_FA,
        help=f"minimum partial spacing in Hz, which sets the window and FFT size (default: {DEFAULT_FA:g})",
    )
    parser.add_argument(
        "--death-db",
        type=float,
        default=DEFAULT_DEATH_DB,
        help=f"peak floor in dB relative to a full-scale sine (default: {DEFAULT_DEATH_DB:g})",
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
    parser.add_argument("path", help="path to a mono WAV file")
    parser.add_argument(
        "-o",
        "--output",
        help="output WAV path (default: input name with transform suffix)",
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


def run_transform(args: argparse.Namespace, kind: str) -> int:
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
        tracks = partial_tracks(audio, args, stft)
        amp_threshold_db, density = notes_thinning(args)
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
) -> list[Track]:
    if stft is None:
        stft = partial_stft(audio, args)
    window_size, _fft_size, _hop = analysis_sizes(audio.sample_rate, args.fa)
    reference = sine_magnitude_reference(window_size, "blackman")
    frames = find_peaks(
        stft,
        max_partials=args.max_partials,
        death_db=args.death_db,
        reference=reference,
        main_lobe=True,
    )
    frame_maxima = [float(np.max(frame)) for frame in stft.magnitude]
    return track_peaks(
        frames,
        min_length=args.min_length,
        frame_maxima=frame_maxima,
        reference=reference,
    )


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
