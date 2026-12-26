import numpy as np

from fortissimo.audio import Audio
from fortissimo.modres import analyze_modres

SAMPLE_RATE = 44100


def test_two_decaying_modes_are_found() -> None:
    resonances = analyze_modres(two_mode_audio())
    frequencies = [resonance.frequency for resonance in resonances]
    assert nearest_distance(frequencies, 440.0) <= 3.0
    assert nearest_distance(frequencies, 1320.0) <= 4.0


def test_faster_decay_has_wider_bandwidth() -> None:
    resonances = analyze_modres(two_mode_audio())
    slow = nearest_resonance(resonances, 440.0)
    fast = nearest_resonance(resonances, 1320.0)
    assert slow is not None
    assert fast is not None
    assert fast.bandwidth > slow.bandwidth
    assert slow.bandwidth > 0.0
    assert fast.bandwidth > 0.0


def test_amp_threshold_drops_a_weak_mode() -> None:
    audio = three_mode_audio()
    loose = analyze_modres(audio, amp_threshold_db=-80.0)
    strict = analyze_modres(audio, amp_threshold_db=-20.0)
    assert nearest_distance([resonance.frequency for resonance in loose], 1760.0) <= 5.0
    assert nearest_distance([resonance.frequency for resonance in strict], 1760.0) > 20.0


def test_modres_resonances_have_no_time_field() -> None:
    resonances = analyze_modres(decaying_sine(440.0, 4.0))
    assert resonances
    assert set(resonances[0].__dataclass_fields__) == {"frequency", "amplitude", "bandwidth"}


def two_mode_audio() -> Audio:
    return mix_audio(
        decaying_sine(440.0, 3.0, amplitude=0.55),
        decaying_sine(1320.0, 14.0, amplitude=0.4),
    )


def three_mode_audio() -> Audio:
    return mix_audio(
        decaying_sine(440.0, 3.0, amplitude=0.5),
        decaying_sine(880.0, 5.0, amplitude=0.35),
        decaying_sine(1760.0, 8.0, amplitude=0.02),
    )


def decaying_sine(frequency: float, bandwidth: float, amplitude: float = 0.5) -> Audio:
    duration = 1.2
    time = np.arange(int(SAMPLE_RATE * duration)) / SAMPLE_RATE
    samples = amplitude * np.sin(2.0 * np.pi * frequency * time) * np.exp(-np.pi * bandwidth * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def mix_audio(*parts: Audio) -> Audio:
    samples = np.zeros_like(parts[0].samples)
    for part in parts:
        samples += part.samples
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def nearest_resonance(resonances, target: float):
    if not resonances:
        return None
    return min(resonances, key=lambda resonance: abs(resonance.frequency - target))


def nearest_distance(frequencies: list[float], target: float) -> float:
    if not frequencies:
        return float("inf")
    return min(abs(frequency - target) for frequency in frequencies)
