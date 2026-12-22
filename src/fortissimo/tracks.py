"""Partial tracking, harmonic tracking, and simple track edits."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from fortissimo.peaks import Peak, amplitude_db, peak_can_birth

# pm2 partial-tracking defaults kept alongside the SPEAR peak rules
DEFAULT_MAX_PARTIALS = 40
DEFAULT_MIN_LENGTH = 0.009


@dataclass
class TrackPoint:
    time: float
    frequency: float
    amplitude: float
    phase: float


@dataclass
class Track:
    track_id: int
    points: list[TrackPoint] = field(default_factory=list)
    harmonic: int = 0

    @property
    def start(self) -> float:
        return self.points[0].time

    @property
    def end(self) -> float:
        return self.points[-1].time

    @property
    def duration(self) -> float:
        return self.end - self.start


def track_peaks(
    frames: list[list[Peak]],
    max_gap: int = 2,
    max_freq_delta: float = 40.0,
    min_length: float = 0.0,
    frame_maxima: list[float] | None = None,
    reference: float | None = None,
    file_peak: float | None = None,
    amp_threshold_db: float | None = None,
) -> list[Track]:
    if (frame_maxima is None) != (reference is None):
        raise ValueError("birth threshold requires frame maxima and a magnitude reference")
    if frame_maxima is not None and len(frame_maxima) != len(frames):
        raise ValueError("frame maxima must match the number of peak frames")
    if (file_peak is None) != (amp_threshold_db is None):
        raise ValueError("amp-threshold birth requires a file peak and an amp-threshold")
    if amp_threshold_db is not None and reference is None:
        raise ValueError("amp-threshold birth requires a magnitude reference")
    file_peak_db = None
    if file_peak is not None and reference is not None:
        file_peak_db = amplitude_db(file_peak, reference)
    tracks: list[Track] = []
    active: dict[int, tuple[Track, int]] = {}
    next_id = 1

    for frame_index, frame in enumerate(frames):
        unmatched = list(frame)
        assigned: dict[int, Peak] = {}
        for track_id, (track, _gap) in list(active.items()):
            if not unmatched:
                break
            last = track.points[-1]
            best_index = nearest_peak_index(unmatched, last.frequency, max_freq_delta)
            if best_index is None:
                continue
            assigned[track_id] = unmatched.pop(best_index)

        surviving: dict[int, tuple[Track, int]] = {}
        for track_id, (track, gap) in active.items():
            if track_id in assigned:
                peak = assigned[track_id]
                track.points.append(peak_to_point(peak))
                surviving[track_id] = (track, 0)
            elif gap + 1 <= max_gap:
                surviving[track_id] = (track, gap + 1)
        active = surviving

        for peak in unmatched:
            if frame_maxima is not None and reference is not None:
                if not peak_can_birth(
                    peak,
                    frame_maxima[frame_index],
                    reference,
                    file_peak_db=file_peak_db,
                    amp_threshold_db=amp_threshold_db,
                ):
                    continue
            track = Track(track_id=next_id, points=[peak_to_point(peak)])
            tracks.append(track)
            active[next_id] = (track, 0)
            next_id += 1

    return drop_short_tracks([track for track in tracks if track.points], min_length)


def drop_short_tracks(tracks: list[Track], min_length: float) -> list[Track]:
    if min_length < 0.0:
        raise ValueError("minimum length must be non-negative")
    if min_length == 0.0:
        return tracks
    return [track for track in tracks if track.duration >= min_length]


def track_harmonics(
    frames: list[list[Peak]],
    f0_times: np.ndarray,
    f0_values: np.ndarray,
    n_harmonics: int = 8,
    max_gap: int = 2,
    tolerance_hz: float = 30.0,
) -> list[Track]:
    tracks = [
        Track(track_id=harmonic, harmonic=harmonic)
        for harmonic in range(1, n_harmonics + 1)
    ]
    gaps = {track.track_id: 0 for track in tracks}

    for frame in frames:
        if not frame:
            for track in tracks:
                gaps[track.track_id] += 1
            continue
        time = frame[0].time
        f0 = float(np.interp(time, f0_times, f0_values, left=f0_values[0], right=f0_values[-1]))
        used: set[int] = set()
        for track in tracks:
            if f0 <= 0.0:
                gaps[track.track_id] += 1
                continue
            target = track.harmonic * f0
            peak_index = nearest_unused_peak(frame, target, tolerance_hz, used)
            if peak_index is None:
                gaps[track.track_id] += 1
                continue
            used.add(peak_index)
            track.points.append(peak_to_point(frame[peak_index]))
            gaps[track.track_id] = 0

    return [track for track in tracks if track.points]


def keep_harmonics(tracks: list[Track], maximum: int) -> list[Track]:
    return [track for track in tracks if 1 <= track.harmonic <= maximum]


def transpose_tracks(tracks: list[Track], ratio: float) -> list[Track]:
    if ratio <= 0:
        raise ValueError("transpose ratio must be positive")
    edited: list[Track] = []
    for track in tracks:
        points = [
            TrackPoint(
                time=point.time,
                frequency=point.frequency * ratio,
                amplitude=point.amplitude,
                phase=point.phase,
            )
            for point in track.points
        ]
        edited.append(Track(track_id=track.track_id, points=points, harmonic=track.harmonic))
    return edited


def stretch_tracks(tracks: list[Track], factor: float) -> list[Track]:
    if factor <= 0:
        raise ValueError("stretch factor must be positive")
    edited: list[Track] = []
    for track in tracks:
        points = [
            TrackPoint(
                time=point.time * factor,
                frequency=point.frequency,
                amplitude=point.amplitude,
                phase=point.phase,
            )
            for point in track.points
        ]
        edited.append(Track(track_id=track.track_id, points=points, harmonic=track.harmonic))
    return edited


def save_tracks(
    path: str | Path,
    tracks: list[Track],
    sample_rate: int,
    n_samples: int,
) -> None:
    lines = [
        f"# fortissimo-tracks sample_rate={sample_rate} n_samples={n_samples}",
        "# id time frequency amplitude phase harmonic",
    ]
    for track in tracks:
        for point in track.points:
            lines.append(
                f"{track.track_id} {point.time:.6f} {point.frequency:.6f} "
                f"{point.amplitude:.8f} {point.phase:.6f} {track.harmonic}"
            )
    Path(path).write_text("\n".join(lines) + "\n")


def load_tracks(path: str | Path) -> tuple[list[Track], int, int]:
    track_path = Path(path)
    if not track_path.is_file():
        raise FileNotFoundError(f"file not found: {track_path}")

    sample_rate = 44100
    n_samples = 0
    tracks: dict[int, Track] = {}
    for raw_line in track_path.read_text().splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            sample_rate, n_samples = parse_track_header(line, sample_rate, n_samples)
            continue
        parts = line.split()
        if len(parts) < 5:
            raise ValueError(f"invalid track line: {line}")
        track_id = int(parts[0])
        harmonic = int(parts[5]) if len(parts) > 5 else 0
        track = tracks.setdefault(track_id, Track(track_id=track_id, harmonic=harmonic))
        track.harmonic = harmonic
        track.points.append(
            TrackPoint(
                time=float(parts[1]),
                frequency=float(parts[2]),
                amplitude=float(parts[3]),
                phase=float(parts[4]),
            )
        )

    loaded = list(tracks.values())
    if n_samples <= 0 and loaded:
        duration = max(track.end for track in loaded)
        n_samples = int(round(duration * sample_rate))
    return loaded, sample_rate, n_samples


def parse_track_header(line: str, sample_rate: int, n_samples: int) -> tuple[int, int]:
    for token in line.split():
        if token.startswith("sample_rate="):
            sample_rate = int(token.split("=", 1)[1])
        if token.startswith("n_samples="):
            n_samples = int(token.split("=", 1)[1])
    return sample_rate, n_samples


def nearest_peak_index(peaks: list[Peak], frequency: float, max_delta: float) -> int | None:
    best_index = None
    best_delta = max_delta
    for index, peak in enumerate(peaks):
        delta = abs(peak.frequency - frequency)
        if delta <= best_delta:
            best_delta = delta
            best_index = index
    return best_index


def nearest_unused_peak(
    peaks: list[Peak],
    frequency: float,
    max_delta: float,
    used: set[int],
) -> int | None:
    best_index = None
    best_delta = max_delta
    for index, peak in enumerate(peaks):
        if index in used:
            continue
        delta = abs(peak.frequency - frequency)
        if delta <= best_delta:
            best_delta = delta
            best_index = index
    return best_index


def peak_to_point(peak: Peak) -> TrackPoint:
    return TrackPoint(
        time=peak.time,
        frequency=peak.frequency,
        amplitude=peak.amplitude,
        phase=peak.phase,
    )
