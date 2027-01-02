"""Run the om-ff tracks transforms in SBCL with stand-ins for OpenMusic."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from fortissimo.tracks import Track, TrackPoint, load_tracks, save_tracks

TESTS = Path(__file__).parent
KERNEL_LISP = TESTS.parent / "om-ff" / "sources" / "kernel.lisp"


@pytest.mark.skipif(shutil.which("sbcl") is None, reason="needs sbcl")
def test_chained_track_transforms(tmp_path: Path) -> None:
    points = [TrackPoint(0.0, 440.0, 0.5, 0.0), TrackPoint(2.0, 440.0, 0.5, 0.0)]
    save_tracks(tmp_path / "tracks.txt", [Track(1, points)], 8000, 16000)
    script = TESTS / "om_ff_tracks_check.lisp"
    completed = subprocess.run(
        ["sbcl", "--script", str(script), str(KERNEL_LISP), f"{tmp_path}/", sys.executable],
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    output_path, status = completed.stdout.splitlines()[-2:]
    assert status == "ok"

    tracks, _, n_samples = load_tracks(output_path)
    last = tracks[0].points[-1]
    assert (last.time, last.frequency, last.amplitude, n_samples) == (4.0, 880.0, 0.25, 32000)
