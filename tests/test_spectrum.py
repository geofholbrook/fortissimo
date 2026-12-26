import numpy as np

from fortissimo.audio import Audio
from fortissimo.spectrum import analyze_spectrum

SAMPLE_RATE = 44100


def test_two_sine_spectrum_finds_both_partials() -> None:
    partials = analyze_spectrum(two_sine_audio(440.0, 1320.0))
    frequencies = [partial.frequency for partial in partials]
    assert nearest_distance(frequencies, 440.0) <= 2.0
    assert nearest_distance(frequencies, 1320.0) <= 2.0


def test_amp_threshold_drops_a_weak_partial() -> None:
    audio = three_sine_audio()
    loose = analyze_spectrum(audio, amp_threshold_db=-80.0)
    strict = analyze_spectrum(audio, amp_threshold_db=-20.0)
    assert nearest_distance([partial.frequency for partial in loose], 1760.0) <= 3.0
    assert nearest_distance([partial.frequency for partial in strict], 1760.0) > 20.0
    assert len(strict) < len(loose)


def test_decay_tail_does_not_add_noise_partials() -> None:
    partials = analyze_spectrum(decay_with_noise_tail())
    frequencies = [partial.frequency for partial in partials]
    assert nearest_distance(frequencies, 440.0) <= 2.0
    assert len(partials) <= 4


def test_spectrum_partials_have_no_time_field() -> None:
    partials = analyze_spectrum(sine_audio(440.0))
    assert partials
    assert set(partials[0].__dataclass_fields__) == {"frequency", "amplitude"}


def sine_audio(frequency: float) -> Audio:
    time = np.arange(SAMPLE_RATE) / SAMPLE_RATE
    samples = 0.5 * np.sin(2.0 * np.pi * frequency * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def two_sine_audio(first: float, second: float) -> Audio:
    time = np.arange(SAMPLE_RATE) / SAMPLE_RATE
    samples = 0.4 * np.sin(2.0 * np.pi * first * time) + 0.3 * np.sin(2.0 * np.pi * second * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def three_sine_audio() -> Audio:
    time = np.arange(SAMPLE_RATE) / SAMPLE_RATE
    samples = (
        0.5 * np.sin(2.0 * np.pi * 440.0 * time)
        + 0.4 * np.sin(2.0 * np.pi * 880.0 * time)
        + 0.02 * np.sin(2.0 * np.pi * 1760.0 * time)
    )
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def decay_with_noise_tail() -> Audio:
    duration = 1.5
    time = np.arange(int(SAMPLE_RATE * duration)) / SAMPLE_RATE
    envelope = np.exp(-6.0 * time)
    tone = 0.6 * envelope * np.sin(2.0 * np.pi * 440.0 * time)
    noise = np.zeros_like(time)
    tail = time >= 0.6
    rng = np.random.default_rng(0)
    noise[tail] = 0.01 * rng.normal(size=int(np.sum(tail)))
    return Audio(samples=tone + noise, sample_rate=SAMPLE_RATE)


def nearest_distance(frequencies: list[float], target: float) -> float:
    if not frequencies:
        return float("inf")
    return min(abs(frequency - target) for frequency in frequencies)
