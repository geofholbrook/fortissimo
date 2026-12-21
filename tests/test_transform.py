from pathlib import Path

import numpy as np

from fortissimo.audio import Audio
from fortissimo.breakpoints import breakpoint_function, load_breakpoints
from fortissimo.stft import analyze, resynthesize
from fortissimo.transform import apply_filter, apply_gain, pitch_shift, time_stretch

SAMPLE_RATE = 44100
FFT_SIZE = 2048
HOP = 512
DURATION = 1.0


def test_stretch_doubles_duration_and_keeps_pitch() -> None:
    audio = sine_audio(440.0)
    stretched = time_stretch(audio, 2.0)

    assert abs(stretched.duration - 2.0) <= HOP / SAMPLE_RATE
    assert abs(peak_hz(stretched) - 440.0) <= 2.0


def test_stretch_factor_one_matches_identity() -> None:
    audio = sine_audio(440.0)
    stretched = time_stretch(audio, 1.0)
    identity = resynthesize(analyze(audio))
    snr = interior_snr_db(identity.samples, stretched.samples, margin=FFT_SIZE)
    assert snr >= 60.0


def test_shift_octave_keeps_duration_and_doubles_pitch() -> None:
    audio = sine_audio(440.0)
    shifted = pitch_shift(audio, 2.0)

    assert abs(shifted.duration - 1.0) <= HOP / SAMPLE_RATE
    assert abs(peak_hz(shifted) - 880.0) <= 4.0


def test_shift_ratio_one_matches_identity() -> None:
    audio = sine_audio(440.0)
    shifted = pitch_shift(audio, 1.0)
    identity = resynthesize(analyze(audio))
    snr = interior_snr_db(identity.samples, shifted.samples, margin=FFT_SIZE)
    assert snr >= 60.0


def test_breakpoint_stretch_matches_expected_duration(tmp_path: Path) -> None:
    path = tmp_path / "stretch.txt"
    path.write_text("0.0 1.0\n0.5 1.0\n0.5 2.0\n1.0 2.0\n")
    times, values = load_breakpoints(path)
    stretched = time_stretch(sine_audio(440.0), breakpoint_function(times, values))

    assert abs(stretched.duration - 1.5) <= 2 * HOP / SAMPLE_RATE


def test_constant_breakpoint_matches_constant_stretch(tmp_path: Path) -> None:
    path = tmp_path / "stretch.txt"
    path.write_text("0.0 2.0\n1.0 2.0\n")
    times, values = load_breakpoints(path)
    audio = sine_audio(440.0)
    from_curve = time_stretch(audio, breakpoint_function(times, values))
    from_factor = time_stretch(audio, 2.0)

    n = min(from_curve.n_samples, from_factor.n_samples)
    snr = interior_snr_db(from_factor.samples[:n], from_curve.samples[:n], margin=FFT_SIZE)
    assert snr >= 60.0


def test_gain_half_halves_rms() -> None:
    audio = sine_audio(440.0)
    quieter = apply_gain(audio, 0.5)
    assert abs(rms(quieter.samples) / rms(audio.samples) - 0.5) < 1e-9


def test_lowpass_cuts_high_sine_and_keeps_low_sine() -> None:
    def lowpass(frequency: float) -> float:
        return 1.0 if frequency <= 1000.0 else 0.0

    low = apply_filter(sine_audio(400.0), lowpass)
    high = apply_filter(sine_audio(2000.0), lowpass)

    low_change_db = 20.0 * np.log10(rms(low.samples) / rms(sine_audio(400.0).samples))
    high_change_db = 20.0 * np.log10(rms(high.samples) / rms(sine_audio(2000.0).samples))
    assert abs(low_change_db) <= 1.0
    assert high_change_db <= -40.0


def interior_snr_db(
    original: np.ndarray,
    reconstructed: np.ndarray,
    margin: int,
) -> float:
    reference = original[margin:-margin]
    estimate = reconstructed[margin:-margin]
    error = reference - estimate
    signal_rms = float(np.sqrt(np.mean(reference**2)))
    error_rms = float(np.sqrt(np.mean(error**2)))
    if error_rms == 0.0:
        return float("inf")
    return 20.0 * float(np.log10(signal_rms / error_rms))


def sine_audio(frequency: float) -> Audio:
    n_samples = int(SAMPLE_RATE * DURATION)
    time = np.arange(n_samples) / SAMPLE_RATE
    samples = 0.5 * np.sin(2.0 * np.pi * frequency * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def peak_hz(audio: Audio) -> float:
    window = np.hanning(audio.n_samples)
    spectrum = np.abs(np.fft.rfft(audio.samples * window))
    peak_bin = int(np.argmax(spectrum))
    return peak_bin * audio.sample_rate / audio.n_samples


def rms(samples: np.ndarray) -> float:
    return float(np.sqrt(np.mean(samples**2)))
