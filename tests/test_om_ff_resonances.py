"""Run the om-ff resonance functions in SBCL with stand-ins for OpenMusic."""

import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from fortissimo.audio import read_wav
from fortissimo.modres import Resonance, save_modres

TESTS = Path(__file__).parent
SOURCES = TESTS.parent / "om-ff" / "sources"


@pytest.mark.skipif(shutil.which("sbcl") is None, reason="needs sbcl")
def test_resonance_lists(tmp_path: Path) -> None:
    save_modres(
        tmp_path / "model.txt",
        [Resonance(440.0, 0.5, 2.0), Resonance(1000.25, 0.25, 8.5)],
        sample_rate=44100,
    )
    script = TESTS / "om_ff_resonances_check.lisp"
    completed = subprocess.run(
        ["sbcl", "--script", str(script), f"{SOURCES}/", f"{tmp_path}/", sys.executable],
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    transposed_path, short_path, status = completed.stdout.splitlines()[-3:]
    assert status == "ok"

    transposed = read_wav(transposed_path)
    assert transposed.sample_rate == 22050
    spectrum = np.abs(np.fft.rfft(transposed.samples))
    peak_hz = np.argmax(spectrum) * transposed.sample_rate / transposed.n_samples
    assert peak_hz == pytest.approx(880.0, abs=2.0)
    assert read_wav(short_path).duration <= 0.5
