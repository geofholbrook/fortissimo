import numpy as np

from fortissimo.modres import Resonance, analyze_modres, load_modres, save_modres
from fortissimo.reson_synth import synthesize_resonances
from fortissimo.audio import Audio

SAMPLE_RATE = 44100


def test_impulse_resynthesis_keeps_frequency_and_decays() -> None:
    audio = synthesize_resonances(
        [Resonance(frequency=440.0, amplitude=0.5, bandwidth=4.0)],
        SAMPLE_RATE,
    )
    assert audio.n_samples > SAMPLE_RATE // 10
    assert audio.peak > 0.4
    assert abs(peak_hz(audio) - 440.0) <= 3.0
    tail = audio.samples[-max(1, SAMPLE_RATE // 100) :]
    assert float(np.max(np.abs(tail))) < 0.05 * audio.peak


def test_wider_bandwidth_makes_a_shorter_file() -> None:
    slow = synthesize_resonances(
        [Resonance(frequency=440.0, amplitude=0.5, bandwidth=2.0)],
        SAMPLE_RATE,
    )
    fast = synthesize_resonances(
        [Resonance(frequency=440.0, amplitude=0.5, bandwidth=12.0)],
        SAMPLE_RATE,
    )
    assert fast.duration < slow.duration


def test_higher_cutoff_ends_sooner() -> None:
    model = [Resonance(frequency=440.0, amplitude=0.5, bandwidth=3.0)]
    quiet = synthesize_resonances(model, SAMPLE_RATE, cutoff_db=-80.0)
    louder = synthesize_resonances(model, SAMPLE_RATE, cutoff_db=-40.0)
    assert louder.duration < quiet.duration


def test_loud_model_stays_within_full_scale() -> None:
    audio = synthesize_resonances(
        [
            Resonance(frequency=440.0, amplitude=1.5, bandwidth=4.0),
            Resonance(frequency=880.0, amplitude=1.2, bandwidth=6.0),
        ],
        SAMPLE_RATE,
    )
    assert audio.peak <= 1.0
    assert audio.peak > 0.99
    stuck = np.count_nonzero(np.abs(audio.samples) >= 0.999)
    assert stuck < audio.n_samples * 0.01


def test_max_duration_caps_a_slow_decay() -> None:
    audio = synthesize_resonances(
        [Resonance(frequency=220.0, amplitude=0.5, bandwidth=0.1)],
        SAMPLE_RATE,
        cutoff_db=-80.0,
        max_duration=0.25,
    )
    assert audio.duration <= 0.25 + 1.0 / SAMPLE_RATE


def test_modres_roundtrip_recovers_partials(tmp_path) -> None:
    model_path = tmp_path / "modes.modres.txt"
    model = [
        Resonance(frequency=440.0, amplitude=0.55, bandwidth=3.0),
        Resonance(frequency=1320.0, amplitude=0.35, bandwidth=10.0),
    ]
    save_modres(model_path, model, SAMPLE_RATE)
    loaded, sample_rate = load_modres(model_path)
    audio = synthesize_resonances(loaded, sample_rate)
    resonances = analyze_modres(audio)
    frequencies = [resonance.frequency for resonance in resonances]
    assert nearest_distance(frequencies, 440.0) <= 4.0
    assert nearest_distance(frequencies, 1320.0) <= 6.0


def peak_hz(audio: Audio) -> float:
    spectrum = np.abs(np.fft.rfft(audio.samples * np.hanning(audio.n_samples)))
    peak_bin = int(np.argmax(spectrum))
    return peak_bin * audio.sample_rate / audio.n_samples


def nearest_distance(frequencies: list[float], target: float) -> float:
    if not frequencies:
        return float("inf")
    return min(abs(frequency - target) for frequency in frequencies)
