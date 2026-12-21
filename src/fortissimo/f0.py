"""Fundamental frequency estimation for monophonic harmonic sounds."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from fortissimo.audio import Audio
from fortissimo.stft import DEFAULT_FFT_SIZE, DEFAULT_HOP, hann_window, n_stft_frames


def estimate_f0(
    audio: Audio,
    fft_size: int = DEFAULT_FFT_SIZE,
    hop: int = DEFAULT_HOP,
    f0_min: float = 50.0,
    f0_max: float = 1000.0,
) -> tuple[np.ndarray, np.ndarray]:
    samples = np.asarray(audio.samples, dtype=np.float64)
    window = hann_window(fft_size)
    pad = fft_size // 2
    padded = np.pad(samples, (pad, pad))
    n_frames = n_stft_frames(samples.shape[0], hop)
    times = np.zeros(n_frames, dtype=np.float64)
    values = np.zeros(n_frames, dtype=np.float64)
    for index in range(n_frames):
        start = index * hop
        frame = padded[start : start + fft_size] * window
        times[index] = (index * hop) / audio.sample_rate
        values[index] = frame_f0(frame, audio.sample_rate, f0_min, f0_max)
    return times, values


def frame_f0(
    frame: np.ndarray,
    sample_rate: int,
    f0_min: float,
    f0_max: float,
    voiced_threshold: float = 0.35,
) -> float:
    if float(np.max(np.abs(frame))) < 1e-8:
        return 0.0

    correlation = np.correlate(frame, frame, mode="full")
    correlation = correlation[correlation.size // 2 :]
    if correlation[0] <= 0.0:
        return 0.0
    correlation = correlation / correlation[0]

    min_lag = max(1, int(np.floor(sample_rate / f0_max)))
    max_lag = min(correlation.size - 2, int(np.ceil(sample_rate / f0_min)))
    if max_lag <= min_lag:
        return 0.0

    peaks = correlation_peaks(correlation, min_lag, max_lag)
    if not peaks:
        return 0.0

    max_peak = max(value for _lag, value in peaks)
    if max_peak < voiced_threshold:
        return 0.0

    lag, _value = next(peak for peak in peaks if peak[1] >= 0.9 * max_peak)
    period = lag + parabolic_offset(correlation, lag)
    if period <= 0.0:
        return 0.0
    coarse = float(sample_rate / period)
    magnitude = np.abs(np.fft.rfft(frame))
    refined = refine_f0(coarse, magnitude, sample_rate, frame.size, f0_min, f0_max)
    if not has_harmonic_support(refined, magnitude, sample_rate, frame.size):
        return 0.0
    return refined


def refine_f0(
    coarse: float,
    magnitude: np.ndarray,
    sample_rate: int,
    fft_size: int,
    f0_min: float,
    f0_max: float,
) -> float:
    peak_frequencies = spectral_peak_frequencies(magnitude, sample_rate, fft_size)
    if not peak_frequencies:
        return coarse

    estimates: list[float] = []
    tolerance = max(30.0, 0.12 * coarse)
    for harmonic in range(1, 9):
        target = harmonic * coarse
        nearest = min(peak_frequencies, key=lambda frequency: abs(frequency - target))
        if abs(nearest - target) <= tolerance:
            estimates.append(nearest / harmonic)
    if not estimates:
        return coarse

    refined = float(np.median(estimates))
    if refined < f0_min or refined > f0_max:
        return coarse
    return refined


def has_harmonic_support(
    f0: float,
    magnitude: np.ndarray,
    sample_rate: int,
    fft_size: int,
) -> bool:
    peaks = spectral_peaks(magnitude, sample_rate, fft_size)
    if not peaks:
        return False
    strongest = max(amplitude for _frequency, amplitude in peaks)
    tolerance = max(25.0, 0.08 * f0)
    for harmonic in range(1, 5):
        target = harmonic * f0
        for frequency, amplitude in peaks:
            if abs(frequency - target) <= tolerance and amplitude >= 0.2 * strongest:
                return True
    return False


def spectral_peak_frequencies(
    magnitude: np.ndarray,
    sample_rate: int,
    fft_size: int,
) -> list[float]:
    return [frequency for frequency, _amplitude in spectral_peaks(magnitude, sample_rate, fft_size)]


def spectral_peaks(
    magnitude: np.ndarray,
    sample_rate: int,
    fft_size: int,
) -> list[tuple[float, float]]:
    if magnitude.size < 3:
        return []
    floor = 0.05 * float(np.max(magnitude))
    peaks: list[tuple[float, float]] = []
    for bin_index in range(1, magnitude.size - 1):
        left = magnitude[bin_index - 1]
        center = magnitude[bin_index]
        right = magnitude[bin_index + 1]
        if center < floor or center < left or center < right:
            continue
        offset = parabolic_offset(magnitude, bin_index)
        amplitude = center - 0.25 * (left - right) * offset
        frequency = (bin_index + offset) * sample_rate / fft_size
        peaks.append((float(frequency), float(amplitude)))
    return peaks


def correlation_peaks(
    correlation: np.ndarray,
    min_lag: int,
    max_lag: int,
) -> list[tuple[int, float]]:
    peaks: list[tuple[int, float]] = []
    for lag in range(min_lag, max_lag + 1):
        left = correlation[lag - 1]
        center = correlation[lag]
        right = correlation[lag + 1]
        if center >= left and center >= right and center > 0.0:
            peaks.append((lag, float(center)))
    return peaks


def parabolic_offset(values: np.ndarray, index: int) -> float:
    left = values[index - 1]
    center = values[index]
    right = values[index + 1]
    denominator = left - 2.0 * center + right
    if denominator == 0.0:
        return 0.0
    return float(0.5 * (left - right) / denominator)


def average_f0(values: np.ndarray) -> float:
    voiced = values[values > 0.0]
    if voiced.size == 0:
        return 0.0
    return float(np.mean(voiced))


def median_f0(values: np.ndarray) -> float:
    voiced = values[values > 0.0]
    if voiced.size == 0:
        return 0.0
    return float(np.median(voiced))


def voiced_frame_count(values: np.ndarray) -> int:
    return int(np.count_nonzero(values > 0.0))


def save_f0(path: str | Path, times: np.ndarray, values: np.ndarray) -> None:
    lines = ["# time f0"]
    for time, value in zip(times, values, strict=True):
        lines.append(f"{time:.6f} {value:.6f}")
    Path(path).write_text("\n".join(lines) + "\n")


def load_f0(path: str | Path) -> tuple[np.ndarray, np.ndarray]:
    f0_path = Path(path)
    if not f0_path.is_file():
        raise FileNotFoundError(f"file not found: {f0_path}")
    times: list[float] = []
    values: list[float] = []
    for raw_line in f0_path.read_text().splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        time_text, value_text = line.split()[:2]
        times.append(float(time_text))
        values.append(float(value_text))
    return np.asarray(times, dtype=np.float64), np.asarray(values, dtype=np.float64)
