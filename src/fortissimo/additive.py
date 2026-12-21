"""Additive synthesis from partial tracks."""

from __future__ import annotations

import numpy as np

from fortissimo.audio import Audio
from fortissimo.tracks import Track


def synthesize_tracks(
    tracks: list[Track],
    sample_rate: int,
    n_samples: int,
) -> Audio:
    output = np.zeros(n_samples, dtype=np.float64)
    times = np.arange(n_samples) / sample_rate
    for track in tracks:
        output += synthesize_track(track, times, sample_rate)
    peak = float(np.max(np.abs(output))) if n_samples else 0.0
    if peak > 1.0:
        output /= peak
    return Audio(samples=output, sample_rate=sample_rate)


def synthesize_track(track: Track, times: np.ndarray, sample_rate: int) -> np.ndarray:
    if len(track.points) == 0:
        return np.zeros_like(times)

    point_times = np.array([point.time for point in track.points], dtype=np.float64)
    frequencies = np.array([point.frequency for point in track.points], dtype=np.float64)
    amplitudes = np.array([point.amplitude for point in track.points], dtype=np.float64)
    start = point_times[0]
    end = point_times[-1]
    active = (times >= start) & (times <= end)
    frequency = np.interp(times, point_times, frequencies)
    amplitude = np.interp(times, point_times, amplitudes)
    amplitude = np.where(active, amplitude, 0.0)

    phase = np.zeros_like(times)
    phase[0] = track.points[0].phase
    phase[1:] = track.points[0].phase + np.cumsum(2.0 * np.pi * frequency[:-1] / sample_rate)
    return amplitude * np.sin(phase)
