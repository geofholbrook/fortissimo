"""Spectral peak picking with parabolic interpolation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fortissimo.stft import Stft, bin_frequency


@dataclass(frozen=True)
class Peak:
    time: float
    frequency: float
    amplitude: float
    phase: float


def find_peaks(stft: Stft, threshold: float = 0.01) -> list[list[Peak]]:
    frames: list[list[Peak]] = []
    for index in range(stft.n_frames):
        frames.append(frame_peaks(stft, index, threshold))
    return frames


def frame_peaks(stft: Stft, frame_index: int, threshold: float) -> list[Peak]:
    magnitude = stft.magnitude[frame_index]
    phase = stft.phase[frame_index]
    if magnitude.size < 3:
        return []

    peak_floor = float(np.max(magnitude)) * threshold
    peaks: list[Peak] = []
    for bin_index in range(1, magnitude.size - 1):
        left = magnitude[bin_index - 1]
        center = magnitude[bin_index]
        right = magnitude[bin_index + 1]
        if center < peak_floor or center < left or center < right:
            continue
        offset, amplitude = parabolic_interpolation(left, center, right)
        frequency = bin_frequency(bin_index + offset, stft.sample_rate, stft.fft_size)
        peaks.append(
            Peak(
                time=float(stft.times[frame_index]),
                frequency=float(frequency),
                amplitude=float(amplitude),
                phase=float(phase[bin_index]),
            )
        )
    return peaks


def parabolic_interpolation(left: float, center: float, right: float) -> tuple[float, float]:
    denominator = left - 2.0 * center + right
    if denominator == 0.0:
        return 0.0, center
    offset = 0.5 * (left - right) / denominator
    amplitude = center - 0.25 * (left - right) * offset
    return float(offset), float(amplitude)


def save_peaks(path: str | Path, frames: list[list[Peak]], sample_rate: int) -> None:
    lines = [
        f"# fortissimo-peaks sample_rate={sample_rate}",
        "# time frequency amplitude phase",
    ]
    for frame in frames:
        for peak in frame:
            lines.append(
                f"{peak.time:.6f} {peak.frequency:.6f} {peak.amplitude:.8f} {peak.phase:.6f}"
            )
    Path(path).write_text("\n".join(lines) + "\n")


def peak_frequencies(frames: list[list[Peak]], frame_index: int) -> list[float]:
    return [peak.frequency for peak in frames[frame_index]]
