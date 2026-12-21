import numpy as np

from fortissimo.audio import Audio
from fortissimo.stft import analyze, resynthesize

SAMPLE_RATE = 44100
FFT_SIZE = 2048
DURATION = 1.0
SNR_DB_MIN = 60.0


def test_identity_resynth_sine_meets_snr() -> None:
    assert_identity_snr(sine_audio())


def test_identity_resynth_chirp_meets_snr() -> None:
    assert_identity_snr(chirp_audio())


def test_identity_resynth_impulse_train_meets_snr() -> None:
    assert_identity_snr(impulse_train_audio())


def assert_identity_snr(audio: Audio) -> None:
    reconstructed = resynthesize(analyze(audio, fft_size=FFT_SIZE))
    assert reconstructed.n_samples == audio.n_samples
    assert reconstructed.sample_rate == audio.sample_rate
    snr = interior_snr_db(audio.samples, reconstructed.samples, margin=FFT_SIZE)
    assert snr >= SNR_DB_MIN, f"interior SNR {snr:.2f} dB is below {SNR_DB_MIN} dB"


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


def sine_audio() -> Audio:
    time = timeline()
    samples = 0.5 * np.sin(2.0 * np.pi * 440.0 * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def chirp_audio() -> Audio:
    time = timeline()
    start_hz = 400.0
    end_hz = 1200.0
    phase = 2.0 * np.pi * (start_hz * time + 0.5 * (end_hz - start_hz) / DURATION * time**2)
    samples = 0.5 * np.sin(phase)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def impulse_train_audio() -> Audio:
    n_samples = int(SAMPLE_RATE * DURATION)
    samples = np.zeros(n_samples, dtype=np.float64)
    samples[FFT_SIZE :: SAMPLE_RATE // 10] = 0.8
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def timeline() -> np.ndarray:
    n_samples = int(SAMPLE_RATE * DURATION)
    return np.arange(n_samples) / SAMPLE_RATE
