"""Impulse resynthesis of a resonance model, in the CNMAT resonators~ style."""

from __future__ import annotations

import math

import numpy as np

from fortissimo.audio import Audio
from fortissimo.modres import Resonance

DEFAULT_CUTOFF_DB = -80.0
DEFAULT_MAX_DURATION = 30.0
TAIL_SECONDS = 0.01


def synthesize_resonances(
    resonances: list[Resonance],
    sample_rate: int,
    cutoff_db: float = DEFAULT_CUTOFF_DB,
    max_duration: float = DEFAULT_MAX_DURATION,
    impulse: float = 1.0,
) -> Audio:
    if sample_rate <= 0:
        raise ValueError("sample rate must be positive")
    if cutoff_db > 0.0:
        raise ValueError("cutoff must be zero or negative")
    if max_duration <= 0.0:
        raise ValueError("max duration must be positive")
    if not resonances:
        raise ValueError("resonance model is empty")

    n_samples = synth_sample_count(resonances, sample_rate, cutoff_db, max_duration)
    output = np.zeros(n_samples, dtype=np.float64)
    for resonance in resonances:
        output += resonate_impulse(resonance, sample_rate, n_samples, impulse)
    output = fit_full_scale(output)
    return Audio(samples=trim_silence(output, cutoff_db), sample_rate=sample_rate)


def synth_sample_count(
    resonances: list[Resonance],
    sample_rate: int,
    cutoff_db: float,
    max_duration: float,
) -> int:
    peak_estimate = sum(abs(resonance.amplitude) for resonance in resonances)
    if peak_estimate <= 0.0:
        return 1
    floor = peak_estimate * (10.0 ** (cutoff_db / 20.0))
    duration = 0.0
    for resonance in resonances:
        amplitude = abs(resonance.amplitude)
        if amplitude <= floor:
            continue
        decay_rate = math.pi * resonance.bandwidth
        duration = max(duration, -math.log(floor / amplitude) / decay_rate)
    duration = min(max_duration, duration + TAIL_SECONDS)
    return max(1, int(math.ceil(duration * sample_rate)))


def resonate_impulse(
    resonance: Resonance,
    sample_rate: int,
    n_samples: int,
    impulse: float,
) -> np.ndarray:
    if (
        resonance.frequency <= 0.0
        or resonance.frequency >= 0.995 * sample_rate * 0.5
        or resonance.bandwidth <= 0.0
    ):
        return np.zeros(n_samples, dtype=np.float64)

    decay_rate = math.pi * resonance.bandwidth
    radius = math.exp(-decay_rate / sample_rate)
    omega = 2.0 * math.pi * resonance.frequency / sample_rate
    sine = math.sin(omega)
    b1 = 2.0 * radius * math.cos(omega)
    b2 = -(radius * radius)
    a1_prime = (resonance.amplitude * sine) / b2

    output = np.zeros(n_samples, dtype=np.float64)
    out1 = 0.0
    out2 = impulse * a1_prime
    for index in range(n_samples):
        yn = out1
        yo = out2
        yo = b1 * yn + b2 * yo
        output[index] = yo
        out2 = yn
        out1 = yo
    return output


def fit_full_scale(samples: np.ndarray) -> np.ndarray:
    if samples.size == 0:
        return samples
    peak = float(np.max(np.abs(samples)))
    if peak <= 1.0:
        return samples
    return samples / peak


def trim_silence(samples: np.ndarray, cutoff_db: float) -> np.ndarray:
    if samples.size == 0:
        return samples
    peak = float(np.max(np.abs(samples)))
    if peak <= 0.0:
        return samples[:1]
    floor = peak * (10.0 ** (cutoff_db / 20.0))
    loud = np.flatnonzero(np.abs(samples) >= floor)
    if loud.size == 0:
        return samples[:1]
    end = min(samples.size, int(loud[-1]) + 1)
    return samples[:end]
