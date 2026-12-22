"""Spectral peak picking with parabolic interpolation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fortissimo.stft import Stft, bin_frequency

DEFAULT_DEATH_DB = -40.0
BIRTH_CURVE_LOW_DB = -24.0
BIRTH_CURVE_RANGE_DB = 32.0
BIRTH_CURVE_SHAPE = 0.0075


@dataclass(frozen=True)
class Peak:
    time: float
    frequency: float
    amplitude: float
    phase: float


def find_peaks(
    stft: Stft,
    threshold: float = 0.01,
    max_partials: int | None = None,
    death_db: float | None = None,
    reference: float | None = None,
    main_lobe: bool = False,
) -> list[list[Peak]]:
    if max_partials is not None and max_partials < 1:
        raise ValueError("max partials must be positive")
    if death_db is not None and (reference is None or reference <= 0.0):
        raise ValueError("death threshold requires a positive magnitude reference")
    frames: list[list[Peak]] = []
    for index in range(stft.n_frames):
        peaks = frame_peaks(
            stft,
            index,
            threshold,
            death_db=death_db,
            reference=reference,
            main_lobe=main_lobe,
        )
        frames.append(limit_partials(peaks, max_partials))
    return frames


def frame_peaks(
    stft: Stft,
    frame_index: int,
    threshold: float,
    death_db: float | None = None,
    reference: float | None = None,
    main_lobe: bool = False,
) -> list[Peak]:
    magnitude = stft.magnitude[frame_index]
    phase = stft.phase[frame_index]
    if magnitude.size < 3:
        return []

    if death_db is None:
        peak_floor = float(np.max(magnitude)) * threshold
    else:
        peak_floor = float(reference) * (10.0 ** (death_db / 20.0))
    peaks: list[Peak] = []
    for bin_index in range(1, magnitude.size - 1):
        left = magnitude[bin_index - 1]
        center = magnitude[bin_index]
        right = magnitude[bin_index + 1]
        if center < peak_floor or center < left or center < right:
            continue
        if main_lobe and not main_lobe_peak(magnitude, bin_index):
            continue
        offset, amplitude = parabolic_interpolation(left, center, right)
        if amplitude < peak_floor:
            continue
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


def main_lobe_peak(magnitude: np.ndarray, bin_index: int) -> bool:
    left_rises = bin_index >= 2 and magnitude[bin_index - 1] > magnitude[bin_index - 2]
    right_falls = (
        bin_index + 2 < magnitude.size and magnitude[bin_index + 1] > magnitude[bin_index + 2]
    )
    return bool(left_rises or right_falls)


def amplitude_db(amplitude: float, reference: float) -> float:
    if amplitude <= 0.0 or reference <= 0.0:
        return float("-inf")
    return float(20.0 * np.log10(amplitude / reference))


def birth_threshold_db(frequency: float, frame_max_db: float) -> float:
    frequency_khz = frequency / 1000.0
    curve = (
        BIRTH_CURVE_LOW_DB
        - BIRTH_CURVE_RANGE_DB
        + BIRTH_CURVE_RANGE_DB * (BIRTH_CURVE_SHAPE ** (frequency_khz / 20.0))
    )
    return frame_max_db + curve


def peak_can_birth(peak: Peak, frame_max: float, reference: float) -> bool:
    frame_max_db = amplitude_db(frame_max, reference)
    return amplitude_db(peak.amplitude, reference) >= birth_threshold_db(peak.frequency, frame_max_db)


def limit_partials(peaks: list[Peak], max_partials: int | None) -> list[Peak]:
    if max_partials is None or len(peaks) <= max_partials:
        return peaks
    loudest = sorted(peaks, key=lambda peak: peak.amplitude, reverse=True)[:max_partials]
    return sorted(loudest, key=lambda peak: peak.frequency)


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
