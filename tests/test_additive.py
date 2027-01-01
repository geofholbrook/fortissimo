import numpy as np
import pytest

from fortissimo.additive import synthesize_tracks
from fortissimo.audio import read_wav
from fortissimo.cli import main
from fortissimo.tracks import Track, TrackPoint

SAMPLE_RATE = 44100


def track(*points: tuple[float, float, float], phase: float = 0.0) -> Track:
    return Track(track_id=1, points=[TrackPoint(*point, phase) for point in points])


def test_track_has_its_frequency_amplitude_and_span() -> None:
    audio = synthesize_tracks(
        [track((0.5, 440.0, 0.25), (1.5, 440.0, 0.25))], SAMPLE_RATE, 2 * SAMPLE_RATE
    )
    start, end = SAMPLE_RATE // 2, 3 * SAMPLE_RATE // 2
    assert not np.any(audio.samples[:start])
    assert not np.any(audio.samples[end:])
    expected = 0.25 * np.sin(2.0 * np.pi * 440.0 * np.arange(SAMPLE_RATE) / SAMPLE_RATE)
    np.testing.assert_allclose(audio.samples[start:end], expected, atol=1e-8)


def test_first_point_sets_the_start_phase() -> None:
    sine = track((0.25, 440.0, 0.5), (0.5, 440.0, 0.5), phase=np.pi / 2)
    audio = synthesize_tracks([sine], SAMPLE_RATE, SAMPLE_RATE)
    assert audio.samples[round(0.25 * SAMPLE_RATE)] == pytest.approx(0.5)


def test_frequency_and_amplitude_follow_curves() -> None:
    glide = track((0.0, 400.0, 0.0), (1.0, 800.0, 0.8))
    samples = synthesize_tracks([glide], SAMPLE_RATE, SAMPLE_RATE).samples
    time = np.arange(SAMPLE_RATE) / SAMPLE_RATE
    expected = 0.8 * time * np.sin(2.0 * np.pi * (400.0 * time + 200.0 * time**2))
    np.testing.assert_allclose(samples, expected, atol=0.03)


def test_tracks_are_summed_and_loud_mixes_are_scaled() -> None:
    low = track((0.0, 300.0, 0.2), (1.0, 300.0, 0.2))
    high = track((0.25, 700.0, 0.3), (0.75, 700.0, 0.3))
    both, *parts = [
        synthesize_tracks(tracks, SAMPLE_RATE, SAMPLE_RATE).samples
        for tracks in ([low, high], [low], [high])
    ]
    np.testing.assert_allclose(both, parts[0] + parts[1])
    loud = track((0.0, 440.0, 0.8), (1.0, 440.0, 0.8))
    assert synthesize_tracks([loud] * 3, SAMPLE_RATE, SAMPLE_RATE).peak == pytest.approx(1.0)


def test_edge_cases() -> None:
    too_high = track((0.0, 30000.0, 1.0), (0.1, 30000.0, 1.0))
    assert synthesize_tracks([too_high], SAMPLE_RATE, 4410).peak == 0.0
    one_point = track((0.05, 440.0, 1.0))
    past_end = track((5.0, 440.0, 1.0), (6.0, 440.0, 1.0))
    assert synthesize_tracks([one_point, past_end], SAMPLE_RATE, 4410).peak == 0.0
    clipped = track((-0.05, 440.0, 0.5), (9.0, 440.0, 0.5))
    assert synthesize_tracks([clipped], SAMPLE_RATE, 4410).peak == pytest.approx(0.5, abs=0.01)


def test_command_uses_last_point_when_length_is_missing(tmp_path) -> None:
    path = tmp_path / "tracks.txt"
    path.write_text("# fortissimo-tracks sample_rate=8000\n1 0 440 0.5 0\n1 0.5 440 0.5 0\n")
    assert main(["additive", str(path)]) == 0
    audio = read_wav(tmp_path / "tracks.wav")
    assert (audio.sample_rate, audio.n_samples) == (8000, 4000)
