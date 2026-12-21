from pathlib import Path

import numpy as np

from fortissimo.audio import Audio
from fortissimo.plot import plot_spectrogram, plot_waveform, spectrogram_peak_hz
from fortissimo.stft import analyze

SAMPLE_RATE = 44100
FREQUENCY = 440.0


def test_waveform_and_spectrogram_images_are_written(tmp_path: Path) -> None:
    audio = sine_audio()
    waveform_path = tmp_path / "waveform.png"
    spectrogram_path = tmp_path / "spectrogram.png"

    plot_waveform(audio, waveform_path)
    plot_spectrogram(analyze(audio), spectrogram_path)

    assert waveform_path.is_file()
    assert spectrogram_path.is_file()
    assert waveform_path.stat().st_size > 0
    assert spectrogram_path.stat().st_size > 0
    assert waveform_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert spectrogram_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_sine_spectrogram_shows_energy_at_440hz() -> None:
    stft = analyze(sine_audio())
    peak_hz = spectrogram_peak_hz(stft)
    bin_width = SAMPLE_RATE / stft.fft_size

    assert abs(peak_hz - FREQUENCY) <= bin_width


def sine_audio() -> Audio:
    n_samples = SAMPLE_RATE // 2
    time = np.arange(n_samples) / SAMPLE_RATE
    samples = 0.5 * np.sin(2.0 * np.pi * FREQUENCY * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)
