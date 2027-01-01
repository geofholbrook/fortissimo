import numpy as np
import pytest

from fortissimo.audio import read_wav
from fortissimo.cli import main
from fortissimo.oscillators import Tone, synthesize_tones

SAMPLE_RATE = 44100


def test_tone_has_its_frequency_amplitude_and_span() -> None:
    audio = synthesize_tones([Tone(0.5, 1.0, 440.0, 0.25)], SAMPLE_RATE)
    start = SAMPLE_RATE // 2
    assert audio.n_samples == start + SAMPLE_RATE
    assert not np.any(audio.samples[:start])
    spectrum = np.abs(np.fft.rfft(audio.samples[start:]))
    assert np.argmax(spectrum) == 440
    assert audio.peak == pytest.approx(0.25, abs=0.001)
    assert abs(audio.samples[-1]) < 0.001


def test_tones_are_summed() -> None:
    low, high = Tone(0.0, 1.0, 300.0, 0.2), Tone(0.25, 0.5, 700.0, 0.3)
    mixed = synthesize_tones([low, high], SAMPLE_RATE).samples
    expected = synthesize_tones([low], SAMPLE_RATE).samples.copy()
    short = synthesize_tones([high], SAMPLE_RATE).samples
    expected[: short.size] += short
    np.testing.assert_allclose(mixed, expected)


def test_loud_mix_is_scaled_not_clipped() -> None:
    audio = synthesize_tones([Tone(0.0, 0.5, 440.0, 0.8)] * 3, SAMPLE_RATE)
    assert audio.peak == pytest.approx(1.0)
    assert np.count_nonzero(np.abs(audio.samples) >= 0.9999) < audio.n_samples * 0.02


def test_tone_above_nyquist_is_silent_and_short_tones_work() -> None:
    assert synthesize_tones([Tone(0.0, 0.1, 30000.0, 1.0)], SAMPLE_RATE).peak == 0.0
    for n_samples in (0, 1, 2, 3):
        tone = Tone(0.0, n_samples / SAMPLE_RATE, 440.0, 1.0)
        assert synthesize_tones([tone], SAMPLE_RATE).n_samples == n_samples


def test_command(tmp_path) -> None:
    path = tmp_path / "tones.txt"
    path.write_text("# fortissimo-oscillators sample_rate=8000\n0 0.5 440 0.5\n")
    assert main(["oscillators", str(path)]) == 0
    audio = read_wav(tmp_path / "tones.wav")
    assert (audio.sample_rate, audio.n_samples) == (8000, 4000)


@pytest.mark.parametrize("text", ["", "0 1 440", "-1 1 440 1", "0 -1 440 1", "0 1 0 1", "0 1 nan 1"])
def test_command_rejects_bad_input(tmp_path, capsys, text: str) -> None:
    path = tmp_path / "tones.txt"
    path.write_text(text)
    assert main(["oscillators", str(path)]) == 1
    assert "error:" in capsys.readouterr().err
