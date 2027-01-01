"""Sine-tone synthesis from a list of notes."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fortissimo.audio import Audio
from fortissimo.reson_synth import fit_full_scale

FADE_SECONDS = 0.005


@dataclass(frozen=True)
class Tone:
    onset: float
    duration: float
    frequency: float
    amplitude: float


def synthesize_tones(tones: list[Tone], sample_rate: int) -> Audio:
    """Mix one sine per tone. The mix is scaled down only if it passes full scale."""
    if sample_rate <= 0:
        raise ValueError("sample rate must be positive")
    if not tones:
        raise ValueError("there are no notes to synthesize")

    n_samples = max(tone_span(tone, sample_rate)[1] for tone in tones)
    output = np.zeros(n_samples, dtype=np.float64)
    for tone in tones:
        start, end = tone_span(tone, sample_rate)
        output[start:end] += synthesize_tone(tone, end - start, sample_rate)
    return Audio(samples=fit_full_scale(output), sample_rate=sample_rate)


def tone_span(tone: Tone, sample_rate: int) -> tuple[int, int]:
    """Return the first sample of TONE and the sample after its last."""
    return (
        int(round(tone.onset * sample_rate)),
        int(round((tone.onset + tone.duration) * sample_rate)),
    )


def synthesize_tone(tone: Tone, n_samples: int, sample_rate: int) -> np.ndarray:
    """Return a sine with short fades. Tones at or above Nyquist are silent."""
    if tone.frequency >= 0.5 * sample_rate:
        return np.zeros(n_samples, dtype=np.float64)
    phase = 2.0 * np.pi * tone.frequency / sample_rate * np.arange(n_samples)
    return tone.amplitude * np.sin(phase) * fade_envelope(n_samples, sample_rate)


def fade_envelope(n_samples: int, sample_rate: int) -> np.ndarray:
    """Return raised-cosine fades that fit inside N_SAMPLES and prevent clicks."""
    envelope = np.ones(n_samples, dtype=np.float64)
    fade = min(int(round(FADE_SECONDS * sample_rate)), n_samples // 2)
    if fade > 0:
        ramp = 0.5 - 0.5 * np.cos(np.pi * np.arange(fade) / fade)
        envelope[:fade] = ramp
        envelope[-fade:] = ramp[::-1]
    return envelope


def load_tones(path: str | Path) -> tuple[list[Tone], int]:
    """Read tones and the sample rate from a text file."""
    tones_path = Path(path)
    if not tones_path.is_file():
        raise FileNotFoundError(f"file not found: {tones_path}")

    sample_rate = 44100
    tones: list[Tone] = []
    for raw_line in tones_path.read_text().splitlines():
        line = raw_line.strip()
        if line.startswith("#"):
            for token in line.split():
                if token.startswith("sample_rate="):
                    sample_rate = int(token.split("=", 1)[1])
        elif line:
            tones.append(parse_tone(line))
    return tones, sample_rate


def parse_tone(line: str) -> Tone:
    parts = line.split()
    if len(parts) != 4:
        raise ValueError(f"expected onset, duration, frequency, and amplitude: {line}")
    tone = Tone(*(float(part) for part in parts))
    if not all(math.isfinite(float(part)) for part in parts):
        raise ValueError(f"note values must be finite: {line}")
    if tone.onset < 0.0 or tone.duration < 0.0:
        raise ValueError(f"note onset and duration must not be negative: {line}")
    if tone.frequency <= 0.0:
        raise ValueError(f"note frequency must be positive: {line}")
    return tone
