from pathlib import Path

import numpy as np
import pytest

from fortissimo.cli import main
from fortissimo.splice import PcmSound, join_files, read_pcm, split_file, write_pcm

SAMPLE_RATE = 8000


def constant(path: Path, value: int, width: int = 2, channels: int = 1, rate: int = SAMPLE_RATE) -> Path:
    """Write 100 ms (800 frames at 8000 Hz) of one sample value."""
    write_pcm(path, PcmSound(np.full((rate // 10, channels), value), rate, width))
    return path


def runs(sound: PcmSound) -> list[tuple[int, int]]:
    """Return (value, count) runs of a mono sound."""
    values = sound.samples[:, 0]
    starts = np.flatnonzero(np.diff(values, prepend=values[0] - 1))
    counts = np.diff(np.append(starts, len(values)))
    return [(int(values[start]), int(count)) for start, count in zip(starts, counts)]


@pytest.mark.parametrize("width", [1, 2, 3, 4])
def test_samples_survive_read_join_and_write(tmp_path: Path, width: int) -> None:
    full_scale = 1 << (8 * width - 1)
    rng = np.random.default_rng(0)
    samples = rng.integers(-full_scale, full_scale, (1000, 2))
    samples[:2] = [[-full_scale, full_scale - 1], [0, -1]]
    write_pcm(tmp_path / "a.wav", PcmSound(samples[:301], SAMPLE_RATE, width))
    write_pcm(tmp_path / "b.wav", PcmSound(samples[301:], SAMPLE_RATE, width))

    joined, onsets = join_files([tmp_path / "a.wav", tmp_path / "b.wav"])
    write_pcm(tmp_path / "joined.wav", joined)

    assert onsets == [0, 301]
    np.testing.assert_array_equal(read_pcm(tmp_path / "joined.wav").samples, samples)


@pytest.mark.parametrize("width", [1, 2, 3, 4])
def test_overlap_is_summed_and_limited(tmp_path: Path, width: int) -> None:
    top = (1 << (8 * width - 1)) - 1
    high = constant(tmp_path / "high.wav", top - 10, width)
    low = constant(tmp_path / "low.wav", 5, width)
    bottom = constant(tmp_path / "bottom.wav", -top, width)
    assert runs(join_files([high, low], [0, 50])[0]) == [(top - 10, 400), (top - 5, 400), (5, 400)]
    assert runs(join_files([high, high], [0, 0])[0]) == [(top, 800)]
    assert runs(join_files([bottom, bottom], [0, 0])[0]) == [(-top - 1, 800)]


def test_gaps_and_unordered_times(tmp_path: Path) -> None:
    low = constant(tmp_path / "low.wav", 1000)
    high = constant(tmp_path / "high.wav", 30000)
    sound, onsets = join_files([high, low], [200.0, 50])
    assert runs(sound) == [(0, 400), (1000, 800), (0, 400), (30000, 800)]
    assert onsets == [1600, 400]


def test_split_cuts_inside_the_sound(tmp_path: Path) -> None:
    samples = np.random.default_rng(0).integers(-30000, 30000, (800, 2))
    path = tmp_path / "noise.wav"
    write_pcm(path, PcmSound(samples, SAMPLE_RATE, 2))

    pieces = split_file(path, [50, 10, 10, 0, 100, 500])
    assert [piece.n_frames for piece in pieces] == [80, 320, 400]
    np.testing.assert_array_equal(np.concatenate([piece.samples for piece in pieces]), samples)

    assert [piece.n_frames for piece in split_file(path, [0])] == [800]
    with pytest.raises(ValueError, match="0 or later"):
        split_file(path, [-1])


def test_split_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    low = str(constant(tmp_path / "low.wav", 1000))
    assert main(["split", low, "--times", "25", "-o", str(tmp_path / "piece.wav")]) == 0
    assert "pieces: 2\n" in capsys.readouterr().out
    assert read_pcm(tmp_path / "piece-001.wav").n_frames == 200
    assert read_pcm(tmp_path / "piece-002.wav").n_frames == 600

    assert main(["split", low, "--times", "25"]) == 0
    assert read_pcm(tmp_path / "low-split-002.wav").n_frames == 600
    assert main(["split", str(tmp_path / "missing.wav"), "--times", "25"]) == 1


def test_errors(tmp_path: Path) -> None:
    mono = constant(tmp_path / "mono.wav", 1)
    others = [
        constant(tmp_path / "stereo.wav", 1, channels=2),
        constant(tmp_path / "rate.wav", 1, rate=44100),
        constant(tmp_path / "wide.wav", 1, width=3),
    ]
    for other in others:
        with pytest.raises(ValueError, match="cannot join"):
            join_files([mono, other])
    with pytest.raises(ValueError, match="1 sounds but 2 times"):
        join_files([mono], [0, 1])
    for bad in (-1, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="0 or later"):
            join_files([mono], [bad])
    with pytest.raises(FileNotFoundError):
        join_files([tmp_path / "missing.wav"])
    (tmp_path / "bad.wav").write_bytes(b"not a wav file")
    with pytest.raises(ValueError, match="could not read"):
        join_files([tmp_path / "bad.wav"])


def test_join_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    low = str(constant(tmp_path / "low.wav", 1000))
    output = tmp_path / "out.wav"
    assert main(["join", low, low, "--times", "0,150.5", "-o", str(output)]) == 0
    printed = capsys.readouterr().out
    assert "sample_rate: 8000\n" in printed
    assert "onsets: 0 1204\n" in printed
    assert read_pcm(output).n_frames == 2004

    assert main(["join", low, low]) == 0
    assert read_pcm(tmp_path / "low-join.wav").n_frames == 1600

    assert main(["join", low, "--times", "0,1", "-o", str(output)]) == 1
    assert "1 sounds but 2 times" in capsys.readouterr().err
