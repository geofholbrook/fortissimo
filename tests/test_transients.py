from pathlib import Path

import numpy as np

from fortissimo.audio import Audio
from fortissimo.transients import (
    analyze_group_delay,
    detect_transients,
    detect_transients_from_audio,
    load_group_delay,
    load_transients,
    save_group_delay,
    save_transients,
    select_transients,
)

SAMPLE_RATE = 44100


def test_click_is_found_near_the_true_start() -> None:
    start = 0.25
    pairs = detect_transients_from_audio(click_audio(start))
    times = marker_times(pairs)
    assert times.size >= 1
    assert np.min(np.abs(times - start)) <= 0.03
    assert_strengths(pairs)


def test_sudden_sine_attack_is_found_near_the_true_start() -> None:
    start = 0.30
    pairs = detect_transients_from_audio(sine_attack_audio(start))
    times = marker_times(pairs)
    assert times.size >= 1
    assert np.min(np.abs(times - start)) <= 0.03
    assert_strengths(pairs)


def test_stationary_sine_has_no_later_markers() -> None:
    times = marker_times(detect_transients_from_audio(faded_sine_audio()))
    later = times[times > 0.08]
    assert later.size == 0


def test_two_clicks_farther_than_the_minimum_gap_make_two_markers() -> None:
    first = 0.20
    second = 0.50
    times = marker_times(detect_transients_from_audio(two_click_audio(first, second)))
    assert times.size >= 2
    assert np.min(np.abs(times - first)) <= 0.03
    assert np.min(np.abs(times - second)) <= 0.03


def test_cached_group_delay_matches_wav_detection(tmp_path: Path) -> None:
    audio = click_audio(0.25)
    analysis = analyze_group_delay(audio)
    cache_path = tmp_path / "click.group-delay.npz"
    save_group_delay(cache_path, analysis)
    loaded = load_group_delay(cache_path)

    from_audio = detect_transients_from_audio(audio)
    from_cache = detect_transients(loaded)
    np.testing.assert_allclose(from_cache, from_audio)


def test_keep_ratio_zero_returns_no_pairs() -> None:
    selected = select_transients(sample_pairs(), keep_ratio=0.0)
    assert selected.shape == (0, 2)


def test_keep_ratio_one_returns_every_pair_in_time_order() -> None:
    selected = select_transients(sample_pairs()[::-1], keep_ratio=1.0)
    np.testing.assert_allclose(selected, sample_pairs())


def test_keep_ratio_keeps_the_strongest_pairs() -> None:
    selected = select_transients(sample_pairs(), keep_ratio=0.5)
    np.testing.assert_allclose(selected, [[0.20, 0.90], [0.40, 0.80]])


def test_kept_count_rises_with_keep_ratio() -> None:
    pairs = np.column_stack((np.linspace(0.0, 0.9, 10), np.linspace(0.1, 1.0, 10)))
    counts = [
        select_transients(pairs, keep_ratio=ratio).shape[0]
        for ratio in (0.0, 0.2, 0.5, 0.8, 1.0)
    ]
    assert counts == [0, 2, 5, 8, 10]


def test_keep_ratio_out_of_range_is_an_error() -> None:
    try:
        select_transients(sample_pairs(), keep_ratio=1.5)
    except ValueError as exc:
        assert "keep-ratio" in str(exc)
    else:
        raise AssertionError("expected a keep-ratio error")


def test_transients_file_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "markers.txt"
    save_transients(path, sample_pairs())
    loaded = load_transients(path)
    assert path.read_text().startswith("# time strength")
    np.testing.assert_allclose(loaded, sample_pairs())


def marker_times(pairs: np.ndarray) -> np.ndarray:
    return pairs[:, 0]


def assert_strengths(pairs: np.ndarray) -> None:
    assert pairs.ndim == 2
    assert pairs.shape[1] == 2
    assert np.all(pairs[:, 1] >= 0.0)
    assert np.all(pairs[:, 1] <= 1.0)


def sample_pairs() -> np.ndarray:
    return np.asarray(
        [[0.10, 0.20], [0.20, 0.90], [0.30, 0.40], [0.40, 0.80]],
        dtype=np.float64,
    )


def click_audio(start: float, amplitude: float = 0.9) -> Audio:
    samples = np.zeros(SAMPLE_RATE, dtype=np.float64)
    index = int(round(start * SAMPLE_RATE))
    samples[index : index + 64] = amplitude
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def two_click_audio(first: float, second: float) -> Audio:
    samples = np.zeros(SAMPLE_RATE, dtype=np.float64)
    for start in (first, second):
        index = int(round(start * SAMPLE_RATE))
        samples[index : index + 64] = 0.9
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def sine_attack_audio(start: float) -> Audio:
    time = np.arange(SAMPLE_RATE) / SAMPLE_RATE
    samples = np.zeros(SAMPLE_RATE, dtype=np.float64)
    onset = int(round(start * SAMPLE_RATE))
    samples[onset:] = 0.5 * np.sin(2.0 * np.pi * 440.0 * time[onset:])
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def faded_sine_audio() -> Audio:
    time = np.arange(SAMPLE_RATE) / SAMPLE_RATE
    fade = np.clip(time / 0.08, 0.0, 1.0)
    samples = 0.5 * np.sin(2.0 * np.pi * 440.0 * time) * fade
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)
