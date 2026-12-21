"""Time stretch, pitch shift, gain, and spectral filtering."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from fortissimo.audio import Audio
from fortissimo.breakpoints import constant_function, integrate_curve
from fortissimo.stft import (
    DEFAULT_FFT_SIZE,
    DEFAULT_HOP,
    analyze,
    analyze_complex,
    bin_frequency,
    resynthesize,
    resynthesize_frames,
)


def time_stretch(
    audio: Audio,
    factor: float | Callable[[float], float],
    fft_size: int = DEFAULT_FFT_SIZE,
    hop: int = DEFAULT_HOP,
) -> Audio:
    curve = as_curve(factor)
    if is_constant(curve, audio.duration, 1.0):
        return resynthesize(analyze(audio, fft_size=fft_size, hop=hop))

    spectra = analyze_complex(audio, fft_size=fft_size, hop=hop)
    n_out = max(int(round(integrate_curve(curve, audio.duration, audio.sample_rate) * audio.sample_rate)), 1)
    magnitude, phase = phase_vocoder(spectra, hop, fft_size, curve, audio.sample_rate, n_out)
    return resynthesize_frames(magnitude, phase, audio.sample_rate, fft_size, hop, n_out)


def pitch_shift(
    audio: Audio,
    ratio: float | Callable[[float], float],
    fft_size: int = DEFAULT_FFT_SIZE,
    hop: int = DEFAULT_HOP,
) -> Audio:
    curve = as_curve(ratio)
    if is_constant(curve, audio.duration, 1.0):
        return resynthesize(analyze(audio, fft_size=fft_size, hop=hop))

    stretched = time_stretch(audio, curve, fft_size=fft_size, hop=hop)
    restored = resample_through_curve(stretched, curve, audio.n_samples, audio.sample_rate)
    return Audio(samples=restored, sample_rate=audio.sample_rate)


def apply_gain(
    audio: Audio,
    gain: float | Callable[[float], float],
) -> Audio:
    curve = gain if callable(gain) else constant_function(float(gain))
    times = np.arange(audio.n_samples) / audio.sample_rate
    envelope = np.array([curve(float(time)) for time in times], dtype=np.float64)
    return Audio(samples=audio.samples * envelope, sample_rate=audio.sample_rate)


def apply_filter(
    audio: Audio,
    gains: Callable[[float], float],
    fft_size: int = DEFAULT_FFT_SIZE,
    hop: int = DEFAULT_HOP,
) -> Audio:
    stft = analyze(audio, fft_size=fft_size, hop=hop)
    bin_gains = np.array(
        [gains(bin_frequency(index, audio.sample_rate, fft_size)) for index in range(stft.n_bins)],
        dtype=np.float64,
    )
    filtered = stft.magnitude * bin_gains
    return resynthesize_frames(
        filtered,
        stft.phase,
        stft.sample_rate,
        stft.fft_size,
        stft.hop,
        stft.n_samples,
    )


def phase_vocoder(
    spectra: np.ndarray,
    hop: int,
    fft_size: int,
    stretch_curve: Callable[[float], float],
    sample_rate: int,
    n_out: int,
) -> tuple[np.ndarray, np.ndarray]:
    n_bins = spectra.shape[1]
    expected = 2.0 * np.pi * np.arange(n_bins) * hop / fft_size
    magnitude: list[np.ndarray] = []
    phase: list[np.ndarray] = []
    analysis_pos = 0.0
    synth_phase = np.angle(spectra[0])
    last_index = spectra.shape[0] - 1

    while True:
        magnitude.append(interpolate_magnitude(spectra, analysis_pos))
        phase.append(synth_phase.copy())
        if hop * (len(magnitude) - 1) >= n_out + fft_size:
            break
        if analysis_pos >= last_index:
            break

        input_time = analysis_pos * hop / sample_rate
        stretch = stretch_curve(input_time)
        if stretch <= 0:
            raise ValueError("stretch and pitch factors must be positive")

        frame_index = min(int(np.floor(analysis_pos)), last_index - 1)
        phase_a = np.angle(spectra[frame_index])
        phase_b = np.angle(spectra[frame_index + 1])
        delta = princarg(phase_b - phase_a - expected)
        synth_phase = synth_phase + expected + delta
        analysis_pos += 1.0 / stretch

    return np.vstack(magnitude), np.vstack(phase)


def interpolate_magnitude(spectra: np.ndarray, position: float) -> np.ndarray:
    last_index = spectra.shape[0] - 1
    if position >= last_index:
        return np.abs(spectra[last_index])
    left = int(np.floor(position))
    frac = position - left
    return (1.0 - frac) * np.abs(spectra[left]) + frac * np.abs(spectra[left + 1])


def resample_through_curve(
    audio: Audio,
    curve: Callable[[float], float],
    n_out: int,
    sample_rate: int,
) -> np.ndarray:
    output_times = np.arange(n_out) / sample_rate
    source_times = np.zeros(n_out, dtype=np.float64)
    accumulated = 0.0
    previous_time = 0.0
    for index, time in enumerate(output_times):
        accumulated += curve(float(previous_time)) * (time - previous_time)
        source_times[index] = accumulated
        previous_time = time

    source_times *= sample_rate
    source_index = np.arange(audio.n_samples, dtype=np.float64)
    return np.interp(source_times, source_index, audio.samples, left=0.0, right=0.0)


def as_curve(value: float | Callable[[float], float]) -> Callable[[float], float]:
    if callable(value):
        return value
    number = float(value)
    if number <= 0:
        raise ValueError("stretch and pitch factors must be positive")
    return constant_function(number)


def is_constant(curve: Callable[[float], float], duration: float, target: float) -> bool:
    probes = np.linspace(0.0, max(duration, 0.0), 8)
    return all(abs(curve(float(time)) - target) < 1e-12 for time in probes)


def princarg(phase: np.ndarray) -> np.ndarray:
    return (phase + np.pi) % (2.0 * np.pi) - np.pi
