"""Gated mean spectrum: one list of salient frequencies and amplitudes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fortissimo.audio import Audio
from fortissimo.notes import DEFAULT_AMP_THRESHOLD_DB
from fortissimo.peaks import magnitude_peaks
from fortissimo.stft import DEFAULT_FA, Stft, analysis_sizes, analyze, sine_magnitude_reference
from fortissimo.tracks import DEFAULT_MAX_PARTIALS

DEFAULT_GATE_DB = -40.0


@dataclass(frozen=True)
class SpectrumPartial:
    frequency: float
    amplitude: float


def analyze_spectrum(
    audio: Audio,
    fa: float = DEFAULT_FA,
    amp_threshold_db: float = DEFAULT_AMP_THRESHOLD_DB,
    gate_db: float = DEFAULT_GATE_DB,
    max_partials: int | None = DEFAULT_MAX_PARTIALS,
    fft_size: int | None = None,
    hop: int | None = None,
) -> list[SpectrumPartial]:
    if amp_threshold_db > 0.0:
        raise ValueError("amp-threshold must be zero or negative")
    if gate_db > 0.0:
        raise ValueError("gate must be zero or negative")
    if max_partials is not None and max_partials < 1:
        raise ValueError("max partials must be positive")

    window_size, _default_fft, _default_hop = analysis_sizes(audio.sample_rate, fa)
    stft = spectrum_stft(audio, fa=fa, fft_size=fft_size, hop=hop)
    magnitude = gated_mean_magnitude(stft, gate_db=gate_db)
    if magnitude.size == 0 or float(np.max(magnitude)) <= 0.0:
        return []

    peak_floor = float(np.max(magnitude)) * (10.0 ** (amp_threshold_db / 20.0))
    peaks = magnitude_peaks(
        magnitude,
        stft.sample_rate,
        stft.fft_size,
        peak_floor,
        main_lobe=True,
    )
    reference = sine_magnitude_reference(window_size, "blackman")
    partials = [
        SpectrumPartial(frequency=frequency, amplitude=amplitude / reference)
        for frequency, amplitude in peaks
    ]
    return limit_spectrum_partials(partials, max_partials)


def spectrum_stft(
    audio: Audio,
    fa: float = DEFAULT_FA,
    fft_size: int | None = None,
    hop: int | None = None,
) -> Stft:
    window_size, default_fft, default_hop = analysis_sizes(audio.sample_rate, fa)
    return analyze(
        audio,
        fft_size=default_fft if fft_size is None else fft_size,
        hop=default_hop if hop is None else hop,
        window_size=window_size,
        window_name="blackman",
    )


def gated_mean_magnitude(stft: Stft, gate_db: float = DEFAULT_GATE_DB) -> np.ndarray:
    if stft.n_frames == 0:
        return np.zeros(stft.n_bins, dtype=np.float64)
    weights = frame_weights(stft, gate_db)
    weight_sum = float(np.sum(weights))
    if weight_sum <= 0.0:
        return np.zeros(stft.n_bins, dtype=np.float64)
    return np.average(stft.magnitude, axis=0, weights=weights)


def save_spectrum(
    path: str | Path,
    partials: list[SpectrumPartial],
    sample_rate: int,
) -> None:
    lines = [
        f"# fortissimo-spectrum sample_rate={sample_rate}",
        "# frequency amplitude",
    ]
    for partial in partials:
        lines.append(f"{partial.frequency:.6f} {partial.amplitude:.8f}")
    Path(path).write_text("\n".join(lines) + "\n")


def frame_weights(stft: Stft, gate_db: float) -> np.ndarray:
    peaks = np.max(stft.magnitude, axis=1)
    loudest = float(np.max(peaks)) if peaks.size else 0.0
    if loudest <= 0.0:
        return np.zeros(stft.n_frames, dtype=np.float64)
    floor = loudest * (10.0 ** (gate_db / 20.0))
    keep = peaks >= floor
    if not np.any(keep):
        keep[int(np.argmax(peaks))] = True
    energy = np.sum(stft.magnitude ** 2, axis=1)
    return np.where(keep, energy, 0.0)


def limit_spectrum_partials(
    partials: list[SpectrumPartial],
    max_partials: int | None,
) -> list[SpectrumPartial]:
    if max_partials is None or len(partials) <= max_partials:
        return sorted(partials, key=lambda partial: partial.frequency)
    loudest = sorted(partials, key=lambda partial: partial.amplitude, reverse=True)[:max_partials]
    return sorted(loudest, key=lambda partial: partial.frequency)
