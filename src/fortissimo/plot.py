"""Waveform and spectrogram plots."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from fortissimo.audio import Audio
from fortissimo.stft import Stft, bin_frequency


def plot_waveform(audio: Audio, path: str | Path) -> Path:
    output = Path(path)
    times = np.arange(audio.n_samples) / audio.sample_rate
    figure, axis = plt.subplots(figsize=(10, 3))
    axis.plot(times, audio.samples, color="black", linewidth=0.6)
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("Amplitude")
    axis.set_title("Waveform")
    axis.set_xlim(0.0, max(audio.duration, 1.0 / audio.sample_rate))
    figure.tight_layout()
    figure.savefig(output, dpi=120)
    plt.close(figure)
    return output


def plot_spectrogram(stft: Stft, path: str | Path) -> Path:
    output = Path(path)
    magnitude_db = 20.0 * np.log10(np.maximum(stft.magnitude.T, 1e-12))
    figure, axis = plt.subplots(figsize=(10, 4))
    image = axis.imshow(
        magnitude_db,
        origin="lower",
        aspect="auto",
        extent=[
            float(stft.times[0]) if stft.n_frames else 0.0,
            float(stft.times[-1]) if stft.n_frames else 0.0,
            0.0,
            stft.sample_rate / 2.0,
        ],
        cmap="magma",
    )
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("Frequency (Hz)")
    axis.set_title("Spectrogram")
    figure.colorbar(image, ax=axis, label="Magnitude (dB)")
    figure.tight_layout()
    figure.savefig(output, dpi=120)
    plt.close(figure)
    return output


def spectrogram_peak_hz(stft: Stft) -> float:
    if stft.n_frames == 0:
        return 0.0
    mean_magnitude = np.mean(stft.magnitude, axis=0)
    peak_bin = int(np.argmax(mean_magnitude))
    return bin_frequency(peak_bin, stft.sample_rate, stft.fft_size)
