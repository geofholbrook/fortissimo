from pathlib import Path

import numpy as np
import pytest

from fortissimo.audio import Audio, read_wav, write_wav

SAMPLE_RATE = 44100
DURATION = 0.25
FREQUENCY = 440.0
AMPLITUDE = 0.5
PCM16_TOLERANCE = 1.0 / 32767.0


def test_wav_roundtrip_recovers_sine(tmp_path: Path) -> None:
    original = sine_audio()
    wav_path = tmp_path / "sine.wav"

    write_wav(wav_path, original)
    loaded = read_wav(wav_path)

    assert loaded.sample_rate == SAMPLE_RATE
    assert loaded.n_samples == original.n_samples
    assert loaded.samples.shape == original.samples.shape
    np.testing.assert_allclose(loaded.samples, original.samples, atol=PCM16_TOLERANCE)


def test_read_wav_missing_file_raises(tmp_path: Path) -> None:
    missing = tmp_path / "missing.wav"
    with pytest.raises(FileNotFoundError, match="file not found"):
        read_wav(missing)


def sine_audio() -> Audio:
    n_samples = int(SAMPLE_RATE * DURATION)
    time = np.arange(n_samples) / SAMPLE_RATE
    samples = AMPLITUDE * np.sin(2.0 * np.pi * FREQUENCY * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)
