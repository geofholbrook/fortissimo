"""Run the om-ff spectrum and oscillator functions in SBCL with stand-ins for OpenMusic."""

import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from fortissimo.audio import read_wav
from fortissimo.spectrum import SpectrumPartial, save_spectrum

TESTS = Path(__file__).parent
SOURCES = TESTS.parent / "om-ff" / "sources"


@pytest.mark.skipif(shutil.which("sbcl") is None, reason="needs sbcl")
def test_spectra_and_oscillators(tmp_path: Path) -> None:
    save_spectrum(
        tmp_path / "spectrum.txt",
        [SpectrumPartial(440.0, 0.5), SpectrumPartial(1000.25, 0.25)],
        sample_rate=44100,
    )
    script = TESTS / "om_ff_spectra_check.lisp"
    completed = subprocess.run(
        ["sbcl", "--script", str(script), f"{SOURCES}/", f"{tmp_path}/", sys.executable],
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    sound_path, status = completed.stdout.splitlines()[-2:]
    assert status == "ok"

    audio = read_wav(sound_path)
    assert audio.sample_rate == 22050
    assert audio.duration == pytest.approx(1.5)
    first = audio.samples[: audio.sample_rate // 2]
    peak_hz = np.argmax(np.abs(np.fft.rfft(first))) * audio.sample_rate / first.size
    assert peak_hz == pytest.approx(440.0, abs=2.0)
