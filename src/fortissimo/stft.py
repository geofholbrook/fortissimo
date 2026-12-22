"""Short-time Fourier transform analysis and identity resynthesis."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fortissimo.audio import Audio

DEFAULT_FFT_SIZE = 2048
DEFAULT_HOP = 512
DEFAULT_FA = 40.0
WINDOW_SEPARATION_BINS = 4


@dataclass(frozen=True)
class Stft:
    magnitude: np.ndarray
    phase: np.ndarray
    times: np.ndarray
    sample_rate: int
    fft_size: int
    hop: int
    n_samples: int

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
    window_size: int | None = None,
    window_name: str = "hann",
) -> Stft:
    if fft_size <= 0 or hop <= 0:
        raise ValueError("fft_size and hop must be positive")
    if fft_size % 2 != 0:
        raise ValueError("fft_size must be even")
    if window_size is None:
        window_size = fft_size
    if window_size <= 0 or window_size > fft_size:
        raise ValueError("window_size must be positive and no larger than fft_size")

    samples = np.asarray(audio.samples, dtype=np.float64)
    window = analysis_window(window_name, window_size)
    pad = window_size // 2
    padded = np.pad(samples, (pad, pad))
    frames = n_stft_frames(samples.shape[0], hop)
    n_bins = fft_size // 2 + 1

    magnitude = np.zeros((frames, n_bins), dtype=np.float64)
    phase = np.zeros((frames, n_bins), dtype=np.float64)
    times = np.zeros(frames, dtype=np.float64)

    for index in range(frames):
        start = index * hop
        frame = np.zeros(fft_size, dtype=np.float64)
        frame[:window_size] = padded[start : start + window_size] * window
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
        n_samples=int(samples.shape[0]),
    )


def analyze_complex(
    audio: Audio,
    fft_size: int = DEFAULT_FFT_SIZE,
    hop: int = DEFAULT_HOP,
) -> np.ndarray:
    if fft_size <= 0 or hop <= 0:
        raise ValueError("fft_size and hop must be positive")
    if fft_size % 2 != 0:
        raise ValueError("fft_size must be even")

    samples = np.asarray(audio.samples, dtype=np.float64)
    window = hann_window(fft_size)
    pad = fft_size // 2
    padded = np.pad(samples, (pad, pad))
    frames = n_stft_frames(samples.shape[0], hop)
    spectra = np.zeros((frames, fft_size // 2 + 1), dtype=np.complex128)
    for index in range(frames):
        start = index * hop
        frame = padded[start : start + fft_size] * window
        spectra[index] = np.fft.rfft(frame)
    return spectra


def resynthesize(stft: Stft) -> Audio:
    return resynthesize_frames(
        stft.magnitude,
        stft.phase,
        stft.sample_rate,
        stft.fft_size,
        stft.hop,
        stft.n_samples,
    )


def resynthesize_frames(
    magnitude: np.ndarray,
    phase: np.ndarray,
    sample_rate: int,
    fft_size: int,
    hop: int,
    n_samples: int,
) -> Audio:
    window = hann_window(fft_size)
    pad = fft_size // 2
    padded_length = n_samples + 2 * pad
    output = np.zeros(padded_length, dtype=np.float64)
    window_sum = np.zeros(padded_length, dtype=np.float64)

    for index in range(magnitude.shape[0]):
        spectrum = magnitude[index] * np.exp(1j * phase[index])
        frame = np.fft.irfft(spectrum, n=fft_size)
        start = index * hop
        stop = start + fft_size
        if start >= padded_length:
            break
        if stop > padded_length:
            overflow = stop - padded_length
            frame = frame[:-overflow]
            window_slice = window[:-overflow]
            stop = padded_length
        else:
            window_slice = window
        output[start:stop] += frame
        window_sum[start:stop] += window_slice

    nonzero = window_sum > 1e-12
    output[nonzero] /= window_sum[nonzero]
    samples = output[pad : pad + n_samples]
    if samples.shape[0] < n_samples:
        samples = np.pad(samples, (0, n_samples - samples.shape[0]))
    return Audio(samples=samples, sample_rate=sample_rate)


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
        n_samples=stft.n_samples,
    )


def load_stft(path: str | Path) -> Stft:
    stft_path = Path(path)
    if not stft_path.is_file():
        raise FileNotFoundError(f"file not found: {stft_path}")
    with np.load(stft_path) as data:
        if "n_samples" not in data.files:
            raise ValueError(f"STFT file is missing n_samples: {stft_path}")
        return Stft(
            magnitude=data["magnitude"],
            phase=data["phase"],
            times=data["times"],
            sample_rate=int(data["sample_rate"]),
            fft_size=int(data["fft_size"]),
            hop=int(data["hop"]),
            n_samples=int(data["n_samples"]),
        )


def analysis_sizes(sample_rate: int, fa: float = DEFAULT_FA) -> tuple[int, int, int]:
    if sample_rate <= 0:
        raise ValueError("sample rate must be positive")
    if fa <= 0.0:
        raise ValueError("frequency resolution must be positive")
    window_size = max(WINDOW_SEPARATION_BINS, int(round(WINDOW_SEPARATION_BINS * sample_rate / fa)))
    fft_size = 1 << (int(np.ceil(np.log2(window_size))) + 1)
    hop = max(1, window_size // 8)
    return window_size, fft_size, hop


def sine_magnitude_reference(window_size: int, window_name: str = "hann") -> float:
    return float(np.sum(analysis_window(window_name, window_size)) / 2.0)


def analysis_window(window_name: str, window_size: int) -> np.ndarray:
    if window_name == "hann":
        return hann_window(window_size)
    if window_name == "blackman":
        return np.blackman(window_size)
    raise ValueError(f"unknown window: {window_name}")


def hann_window(fft_size: int) -> np.ndarray:
    return np.hanning(fft_size + 1)[:-1]


def bin_frequency(bin_index: int, sample_rate: int, fft_size: int) -> float:
    return bin_index * sample_rate / fft_size
