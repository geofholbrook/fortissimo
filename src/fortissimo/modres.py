"""Resonance-model analysis: frequencies, amplitudes, and bandwidths."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fortissimo.audio import Audio
from fortissimo.notes import DEFAULT_AMP_THRESHOLD_DB
from fortissimo.peaks import magnitude_peaks
from fortissimo.stft import DEFAULT_FA, analysis_sizes, sine_magnitude_reference
from fortissimo.tracks import DEFAULT_MAX_PARTIALS

DEFAULT_ITERATIONS = 6
MIN_WINDOW = 256
MIN_BANDWIDTH_HZ = 0.1
PEAK_FLOOR_DB = -50.0
MATCH_HZ = 8.0
ELEMENTARY_FLOOR_DB = -60.0
ATTACK_FRACTION = 0.01


@dataclass(frozen=True)
class Resonance:
    frequency: float
    amplitude: float
    bandwidth: float


def analyze_modres(
    audio: Audio,
    fa: float = DEFAULT_FA,
    amp_threshold_db: float = DEFAULT_AMP_THRESHOLD_DB,
    max_partials: int | None = DEFAULT_MAX_PARTIALS,
    iterations: int = DEFAULT_ITERATIONS,
) -> list[Resonance]:
    if amp_threshold_db > 0.0:
        raise ValueError("amp-threshold must be zero or negative")
    if max_partials is not None and max_partials < 1:
        raise ValueError("max partials must be positive")
    if iterations < 1:
        raise ValueError("iterations must be positive")
    if audio.n_samples < 2 * MIN_WINDOW:
        raise ValueError("modres needs a longer sound")

    samples = np.asarray(audio.samples, dtype=np.float64)
    onset = attack_index(samples)
    model: list[Resonance] = []
    for window_size in window_schedule(audio.sample_rate, audio.n_samples - onset, fa, iterations):
        elementary = elementary_resonances(
            samples,
            audio.sample_rate,
            onset,
            window_size,
        )
        threshold = match_hz(audio.sample_rate, window_size)
        model = collapse_resonances(merge_resonances(model, elementary, threshold), threshold)
    return select_resonances(model, amp_threshold_db, max_partials)


def load_modres(path: str | Path) -> tuple[list[Resonance], int]:
    model_path = Path(path)
    if not model_path.is_file():
        raise FileNotFoundError(f"file not found: {model_path}")

    sample_rate = 44100
    resonances: list[Resonance] = []
    for raw_line in model_path.read_text().splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            sample_rate = parse_modres_header(line, sample_rate)
            continue
        parts = line.split()
        if len(parts) < 3:
            raise ValueError(f"invalid resonance line: {line}")
        frequency = float(parts[0])
        amplitude = float(parts[1])
        bandwidth = float(parts[2])
        if frequency <= 0.0:
            raise ValueError(f"resonance frequency must be positive: {line}")
        if bandwidth <= 0.0:
            raise ValueError(f"resonance bandwidth must be positive: {line}")
        resonances.append(
            Resonance(frequency=frequency, amplitude=amplitude, bandwidth=bandwidth)
        )
    return resonances, sample_rate


def parse_modres_header(line: str, sample_rate: int) -> int:
    for token in line.split():
        if token.startswith("sample_rate="):
            sample_rate = int(token.split("=", 1)[1])
    return sample_rate


def save_modres(path: str | Path, resonances: list[Resonance], sample_rate: int) -> None:
    lines = [
        f"# fortissimo-modres sample_rate={sample_rate}",
        "# frequency amplitude bandwidth",
    ]
    for resonance in resonances:
        lines.append(
            f"{resonance.frequency:.6f} {resonance.amplitude:.8f} {resonance.bandwidth:.6f}"
        )
    Path(path).write_text("\n".join(lines) + "\n")


def window_schedule(
    sample_rate: int,
    n_samples: int,
    fa: float,
    iterations: int,
) -> list[int]:
    partial_window, _fft_size, _hop = analysis_sizes(sample_rate, fa)
    size = max(MIN_WINDOW, partial_window // 4)
    sizes: list[int] = []
    while size * 2 <= n_samples and len(sizes) < iterations:
        sizes.append(size)
        size *= 2
    if not sizes and n_samples >= 2 * MIN_WINDOW:
        sizes.append(max(MIN_WINDOW, n_samples // 2))
    return sizes


def elementary_resonances(
    samples: np.ndarray,
    sample_rate: int,
    onset: int,
    window_size: int,
) -> list[Resonance]:
    second_start = onset + window_size
    if second_start + window_size > samples.shape[0]:
        return []

    fft_size = fft_size_for(window_size)
    first = window_peaks(samples, onset, window_size, fft_size, sample_rate)
    second = window_peaks(samples, second_start, window_size, fft_size, sample_rate)
    delta_t = window_size / sample_rate
    first_center = (onset + window_size / 2.0) / sample_rate
    onset_time = onset / sample_rate
    reference = sine_magnitude_reference(window_size, "blackman")
    threshold = match_hz(sample_rate, window_size)
    resonances: list[Resonance] = []
    used: set[int] = set()

    for frequency_1, amplitude_1 in first:
        match_index = nearest_peak_index(second, frequency_1, threshold, used)
        if match_index is None:
            continue
        used.add(match_index)
        frequency_2, amplitude_2 = second[match_index]
        bandwidth = decay_bandwidth(amplitude_1, amplitude_2, delta_t)
        amplitude = initial_amplitude(
            amplitude_1 / reference,
            bandwidth,
            first_center - onset_time,
        )
        if amplitude <= 0.0:
            continue
        frequency = frequency_1 if amplitude_1 >= amplitude_2 else frequency_2
        resonances.append(
            Resonance(
                frequency=frequency,
                amplitude=amplitude,
                bandwidth=bandwidth,
            )
        )
    return keep_loud_resonances(resonances, ELEMENTARY_FLOOR_DB)


def window_peaks(
    samples: np.ndarray,
    start: int,
    window_size: int,
    fft_size: int,
    sample_rate: int,
) -> list[tuple[float, float]]:
    window = np.blackman(window_size)
    frame = np.zeros(fft_size, dtype=np.float64)
    chunk = samples[start : start + window_size]
    frame[: chunk.shape[0]] = chunk * window[: chunk.shape[0]]
    magnitude = np.abs(np.fft.rfft(frame))
    if magnitude.size == 0 or float(np.max(magnitude)) <= 0.0:
        return []
    peak_floor = float(np.max(magnitude)) * (10.0 ** (PEAK_FLOOR_DB / 20.0))
    return magnitude_peaks(magnitude, sample_rate, fft_size, peak_floor, main_lobe=True)


def merge_resonances(
    previous: list[Resonance],
    current: list[Resonance],
    threshold_hz: float,
) -> list[Resonance]:
    if not previous:
        return list(current)
    if not current:
        return list(previous)

    used_current: set[int] = set()
    merged: list[Resonance] = []
    for old in previous:
        match_index = nearest_resonance_index(current, old.frequency, threshold_hz, used_current)
        if match_index is None:
            merged.append(old)
            continue
        used_current.add(match_index)
        new = current[match_index]
        merged.append(
            Resonance(
                frequency=new.frequency,
                amplitude=new.amplitude,
                bandwidth=new.bandwidth,
            )
        )
    for index, resonance in enumerate(current):
        if index not in used_current:
            merged.append(resonance)
    return sorted(merged, key=lambda resonance: resonance.frequency)


def select_resonances(
    resonances: list[Resonance],
    amp_threshold_db: float,
    max_partials: int | None,
) -> list[Resonance]:
    if not resonances:
        return []
    loudest = max(resonance.amplitude for resonance in resonances)
    if loudest <= 0.0:
        return []
    floor = loudest * (10.0 ** (amp_threshold_db / 20.0))
    kept = [resonance for resonance in resonances if resonance.amplitude >= floor]
    if max_partials is not None and len(kept) > max_partials:
        kept = sorted(kept, key=lambda resonance: resonance.amplitude, reverse=True)[:max_partials]
    return sorted(kept, key=lambda resonance: resonance.frequency)


def attack_index(samples: np.ndarray) -> int:
    peak = float(np.max(np.abs(samples))) if samples.size else 0.0
    if peak <= 0.0:
        return 0
    hits = np.flatnonzero(np.abs(samples) >= ATTACK_FRACTION * peak)
    if hits.size == 0:
        return 0
    return int(hits[0])


def fft_size_for(window_size: int) -> int:
    return 1 << (int(np.ceil(np.log2(window_size))) + 1)


def match_hz(sample_rate: int, window_size: int) -> float:
    fft_size = fft_size_for(window_size)
    return max(MATCH_HZ, 2.0 * sample_rate / fft_size)


def keep_loud_resonances(resonances: list[Resonance], floor_db: float) -> list[Resonance]:
    if not resonances:
        return []
    loudest = max(resonance.amplitude for resonance in resonances)
    if loudest <= 0.0:
        return []
    floor = loudest * (10.0 ** (floor_db / 20.0))
    return [resonance for resonance in resonances if resonance.amplitude >= floor]


def collapse_resonances(resonances: list[Resonance], threshold_hz: float) -> list[Resonance]:
    kept: list[Resonance] = []
    for resonance in sorted(resonances, key=lambda item: item.amplitude, reverse=True):
        if all(abs(resonance.frequency - other.frequency) >= threshold_hz for other in kept):
            kept.append(resonance)
    return sorted(kept, key=lambda resonance: resonance.frequency)


def decay_bandwidth(amplitude_1: float, amplitude_2: float, delta_t: float) -> float:
    if delta_t <= 0.0 or amplitude_1 <= 0.0:
        return MIN_BANDWIDTH_HZ
    ratio = amplitude_2 / amplitude_1
    if ratio >= 1.0:
        return MIN_BANDWIDTH_HZ
    ratio = max(ratio, 1e-12)
    bandwidth = -math.log(ratio) / (math.pi * delta_t)
    return max(MIN_BANDWIDTH_HZ, float(bandwidth))


def initial_amplitude(amplitude: float, bandwidth: float, elapsed: float) -> float:
    if elapsed <= 0.0:
        return amplitude
    return float(amplitude * math.exp(math.pi * bandwidth * elapsed))


def nearest_peak_index(
    peaks: list[tuple[float, float]],
    frequency: float,
    threshold_hz: float,
    used: set[int],
) -> int | None:
    best_index: int | None = None
    best_delta = threshold_hz
    for index, (peak_frequency, _amplitude) in enumerate(peaks):
        if index in used:
            continue
        delta = abs(peak_frequency - frequency)
        if delta < best_delta:
            best_delta = delta
            best_index = index
    return best_index


def nearest_resonance_index(
    resonances: list[Resonance],
    frequency: float,
    threshold_hz: float,
    used: set[int],
) -> int | None:
    best_index: int | None = None
    best_delta = threshold_hz
    for index, resonance in enumerate(resonances):
        if index in used:
            continue
        delta = abs(resonance.frequency - frequency)
        if delta < best_delta:
            best_delta = delta
            best_index = index
    return best_index
