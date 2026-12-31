"""Run the om-ff marker functions in SBCL with stand-ins for OpenMusic."""

import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from fortissimo.splice import PcmSound, write_pcm

TESTS = Path(__file__).parent
MARKERS_LISP = TESTS.parent / "om-ff" / "sources" / "markers.lisp"


@pytest.mark.skipif(shutil.which("sbcl") is None, reason="needs sbcl")
def test_split_and_join_sounds(tmp_path: Path) -> None:
    noise = np.random.default_rng(0).integers(-(1 << 23), 1 << 23, (8000, 2))
    write_pcm(tmp_path / "noise.wav", PcmSound(noise, sample_rate=8000, sample_width=3))

    script = TESTS / "om_ff_markers_check.lisp"
    completed = subprocess.run(
        ["sbcl", "--script", str(script), str(MARKERS_LISP), f"{tmp_path}/", sys.executable],
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert completed.stdout.endswith("ok\n")
