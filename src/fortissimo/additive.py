"""Additive synthesis: sine waves with frequency and amplitude curves.

Each track is one sine. It starts at the first point and ends at the last.
The points can come from partial tracking or from composed notes.
"""

from __future__ import annotations

import numpy as np

from fortissimo.audio import Audio
from fortissimo.tracks import Track


def synthesize_tracks(
    tracks: list[Track],
    sample_rate: int,
    n_samples: int,
) -> Audio:
    """Mix one sine per track. The mix is scaled down only if it passes full scale."""
    output = np.zeros(n_samples, dtype=np.float64)
    for track in tracks:
        if track.points:
            start, end = track_span(track, sample_rate, n_samples)
            output[start:end] += synthesize_track(track, start, end, sample_rate)
    peak = float(np.max(np.abs(output))) if n_samples else 0.0
    if peak > 1.0:
        output /= peak
    return Audio(samples=output, sample_rate=sample_rate)


def track_span(track: Track, sample_rate: int, n_samples: int) -> tuple[int, int]:
    """Return the first sample of TRACK and the sample after its last, inside the output."""
    start = min(max(int(round(track.start * sample_rate)), 0), n_samples)
    end = min(max(int(round(track.end * sample_rate)), start), n_samples)
    return start, end


def synthesize_track(track: Track, start: int, end: int, sample_rate: int) -> np.ndarray:
    """Return samples START to END of TRACK. It is silent at or above Nyquist.

    The phase begins at the phase of the first point and then follows the
    frequency curve. The phases of later points are not used.
    """
    if end <= start:
        return np.zeros(0, dtype=np.float64)
    times = np.arange(start, end) / sample_rate
    point_times = np.array([point.time for point in track.points], dtype=np.float64)
    frequencies = np.array([point.frequency for point in track.points], dtype=np.float64)
    amplitudes = np.array([point.amplitude for point in track.points], dtype=np.float64)
    frequency = np.interp(times, point_times, frequencies)
    amplitude = np.interp(times, point_times, amplitudes)
    amplitude = np.where(frequency < 0.5 * sample_rate, amplitude, 0.0)

    phase = np.full_like(times, track.points[0].phase)
    phase[1:] += np.cumsum(2.0 * np.pi * frequency[:-1] / sample_rate)
    return amplitude * np.sin(phase)
