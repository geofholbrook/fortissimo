"""Stretch, shift, and gain on tracks files."""

from pathlib import Path

import numpy as np
import pytest

from fortissimo.cli import main
from fortissimo.tracks import Track, TrackPoint, load_tracks, save_tracks

RATE = 8000


@pytest.fixture
def source(tmp_path: Path) -> Path:
    """Two tracks: one from 0 to 2 s with only its end points, one from 1 to 1.5 s."""
    path = tmp_path / "tracks.txt"
    tracks = [
        Track(1, [TrackPoint(0.0, 440.0, 0.5, 0.25), TrackPoint(2.0, 440.0, 0.5, 0.0)], 1),
        Track(2, [TrackPoint(1.0, 880.0, 0.2, 0.0), TrackPoint(1.5, 880.0, 0.2, 0.0)], 2),
    ]
    save_tracks(path, tracks, RATE, 2 * RATE)
    return path


def transform(source: Path, *args: str) -> tuple[list[Track], int]:
    output = source.with_name("out.txt")
    assert main([args[0], str(source), *args[1:], "-o", str(output)]) == 0
    tracks, sample_rate, n_samples = load_tracks(output)
    assert sample_rate == RATE
    assert [(track.track_id, track.harmonic) for track in tracks] == [(1, 1), (2, 2)]
    assert tracks[0].points[0].phase == 0.25
    return tracks, n_samples


def curve(source: Path, text: str) -> str:
    path = source.with_name("curve.txt")
    path.write_text(text)
    return str(path)


def value_at(track: Track, time: float, name: str) -> float:
    times = [point.time for point in track.points]
    return float(np.interp(time, times, [getattr(point, name) for point in track.points]))


def test_constants(source: Path) -> None:
    tracks, n_samples = transform(source, "stretch", "--factor", "2")
    assert (tracks[1].start, tracks[1].end, n_samples) == (2.0, 3.0, 4 * RATE)
    assert tracks[1].points[0].frequency == 880.0
    assert len(tracks[0].points) == 2

    tracks, n_samples = transform(source, "shift", "--ratio", "1.5")
    assert (tracks[1].points[0].frequency, tracks[1].end, n_samples) == (1320.0, 1.5, 2 * RATE)

    tracks, _ = transform(source, "gain", "--factor", "0.5")
    assert (tracks[0].points[0].amplitude, tracks[0].points[0].frequency) == (0.25, 440.0)


def test_stretch_curve_is_integrated(source: Path) -> None:
    """The factor rises from 1 to 3, so time t moves to t + t^2 / 2."""
    tracks, n_samples = transform(source, "stretch", "--breakpoints", curve(source, "0 1\n2 3\n"))
    assert tracks[1].start == pytest.approx(1.5, abs=1e-5)
    assert tracks[1].end == pytest.approx(2.625, abs=1e-5)
    assert n_samples == 4 * RATE


def test_curves_are_followed_between_distant_points(source: Path) -> None:
    breakpoints = curve(source, "0 1\n1 2\n2 1\n")
    tracks, _ = transform(source, "shift", "--breakpoints", breakpoints)
    assert value_at(tracks[0], 1.0, "frequency") == pytest.approx(880.0, abs=0.01)
    assert value_at(tracks[1], 1.5, "frequency") == pytest.approx(1320.0, abs=0.01)
    tracks, _ = transform(source, "gain", "--breakpoints", breakpoints)
    assert value_at(tracks[0], 0.5, "amplitude") == pytest.approx(0.75, abs=1e-4)


def test_errors(source: Path, capsys: pytest.CaptureFixture[str]) -> None:
    empty = source.with_name("empty.txt")
    empty.write_text("# fortissimo-tracks sample_rate=8000 n_samples=10\n")
    zero = curve(source, "0 1\n1 0\n")
    for args in (
        ["stretch", str(source), "--factor", "0"],
        ["stretch", str(source), "--breakpoints", zero],
        ["shift", str(source), "--breakpoints", zero],
        ["gain", str(empty), "--factor", "1"],
        ["gain", str(source.with_name("missing.txt")), "--factor", "1"],
    ):
        assert main(args) == 1
        assert "error:" in capsys.readouterr().err
