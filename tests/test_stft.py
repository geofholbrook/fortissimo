from pathlib import Path

import numpy as np

from fortissimo.audio import Audio
from fortissimo.stft import analyze, bin_frequency, load_stft, n_stft_frames, save_stft

SAMPLE_RATE = 44100
FFT_SIZE = 2048
HOP = 512
FREQUENCY = 440.0


def test_frame_count_matches_length_hop_formula() -> None:
    n_samples = 44100
    audio = Audio(samples=np.zeros(n_samples), sample_rate=SAMPLE_RATE)
    stft = analyze(audio, fft_size=FFT_SIZE, hop=HOP)

    expected = n_stft_frames(n_samples, HOP)
    assert expected == 1 + n_samples // HOP
    assert stft.n_frames == expected
    assert stft.n_bins == FFT_SIZE // 2 + 1
    np.testing.assert_allclose(stft.times, np.arange(expected) * HOP / SAMPLE_RATE)


def test_sine_peak_is_within_one_bin_of_440hz() -> None:
    audio = sine_audio(duration=0.5)
    stft = analyze(audio, fft_size=FFT_SIZE, hop=HOP)
    interior = stft.magnitude[stft.n_frames // 2]
    peak_bin = int(np.argmax(interior))
    peak_hz = bin_frequency(peak_bin, SAMPLE_RATE, FFT_SIZE)
    bin_width = SAMPLE_RATE / FFT_SIZE

    assert abs(peak_hz - FREQUENCY) <= bin_width


def test_silence_has_near_zero_magnitude() -> None:
    audio = Audio(samples=np.zeros(SAMPLE_RATE // 2), sample_rate=SAMPLE_RATE)
    stft = analyze(audio, fft_size=FFT_SIZE, hop=HOP)

    assert stft.n_frames == n_stft_frames(audio.n_samples, HOP)
    assert float(np.max(stft.magnitude)) < 1e-12


def test_stft_npz_roundtrip(tmp_path: Path) -> None:
    stft = analyze(sine_audio(duration=0.25), fft_size=FFT_SIZE, hop=HOP)
    path = tmp_path / "analysis.npz"
    save_stft(path, stft)
    loaded = load_stft(path)

    assert loaded.sample_rate == stft.sample_rate
    assert loaded.fft_size == stft.fft_size
    assert loaded.hop == stft.hop
    assert loaded.n_samples == stft.n_samples
    np.testing.assert_allclose(loaded.magnitude, stft.magnitude)
    np.testing.assert_allclose(loaded.phase, stft.phase)
    np.testing.assert_allclose(loaded.times, stft.times)


def sine_audio(duration: float) -> Audio:
    n_samples = int(SAMPLE_RATE * duration)
    time = np.arange(n_samples) / SAMPLE_RATE
    samples = 0.5 * np.sin(2.0 * np.pi * FREQUENCY * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)
