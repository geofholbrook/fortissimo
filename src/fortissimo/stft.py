"""Short-time Fourier transform analysis."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fortissimo.audio import Audio

DEFAULT_FFT_SIZE = 2048
DEFAULT_HOP = 512


@dataclass(frozen=True)
class Stft:
    magnitude: np.ndarray
    phase: np.ndarray
    times: np.ndarray
    sample_rate: int
    fft_size: int
    hop: int

    @property
    def n_frames(self) -> int:
        return int(self.magnitude.shape[0])

    @property
    def n_bins(self) -> int:
        return int(self.magnitude.shape[1])


def analyze(
    audio: Audio,
    fft_size: int = DEFAULT_FFT_SIZE,
    hop: int = DEFAULT_HOP,
) -> Stft:
    if fft_size <= 0 or hop <= 0:
        raise ValueError("fft_size and hop must be positive")
    if fft_size % 2 != 0:
        raise ValueError("fft_size must be even")

    samples = np.asarray(audio.samples, dtype=np.float64)
    window = hann_window(fft_size)
    pad = fft_size // 2
    padded = np.pad(samples, (pad, pad))
    frames = n_stft_frames(samples.shape[0], hop)
    n_bins = fft_size // 2 + 1

    magnitude = np.zeros((frames, n_bins), dtype=np.float64)
    phase = np.zeros((frames, n_bins), dtype=np.float64)
    times = np.zeros(frames, dtype=np.float64)

    for index in range(frames):
        start = index * hop
        frame = padded[start : start + fft_size] * window
        spectrum = np.fft.rfft(frame)
        magnitude[index] = np.abs(spectrum)
        phase[index] = np.angle(spectrum)
        times[index] = (index * hop) / audio.sample_rate

    return Stft(
        magnitude=magnitude,
        phase=phase,
        times=times,
        sample_rate=audio.sample_rate,
        fft_size=fft_size,
        hop=hop,
    )


def n_stft_frames(n_samples: int, hop: int = DEFAULT_HOP) -> int:
    if n_samples <= 0:
        return 0
    return 1 + n_samples // hop


def save_stft(path: str | Path, stft: Stft) -> None:
    np.savez(
        Path(path),
        magnitude=stft.magnitude,
        phase=stft.phase,
        times=stft.times,
        sample_rate=stft.sample_rate,
        fft_size=stft.fft_size,
        hop=stft.hop,
    )


def load_stft(path: str | Path) -> Stft:
    stft_path = Path(path)
    if not stft_path.is_file():
        raise FileNotFoundError(f"file not found: {stft_path}")
    with np.load(stft_path) as data:
        return Stft(
            magnitude=data["magnitude"],
            phase=data["phase"],
            times=data["times"],
            sample_rate=int(data["sample_rate"]),
            fft_size=int(data["fft_size"]),
            hop=int(data["hop"]),
        )


def hann_window(fft_size: int) -> np.ndarray:
    return np.hanning(fft_size + 1)[:-1]


def bin_frequency(bin_index: int, sample_rate: int, fft_size: int) -> float:
    return bin_index * sample_rate / fft_size
