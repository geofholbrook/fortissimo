"""Run the om-ff marker functions in SBCL with stand-ins for OpenMusic."""

import shutil
import struct
import subprocess
import wave
from pathlib import Path

import numpy as np
import pytest

TESTS = Path(__file__).parent
MARKERS_LISP = TESTS.parent / "om-ff" / "sources" / "markers.lisp"
SAMPLE_RATE = 8000


@pytest.mark.skipif(shutil.which("sbcl") is None, reason="needs sbcl")
def test_split_and_join_sounds(tmp_path: Path) -> None:
    write_noise(tmp_path / "mono16.wav", channels=1, sample_width=2)
    write_noise(tmp_path / "stereo24.wav", channels=2, sample_width=3)
    write_frames(tmp_path / "low.wav", 1, 2, struct.pack("<h", 1000) * 800)
    write_frames(tmp_path / "high.wav", 1, 2, struct.pack("<h", 30000) * 800)
    write_frames(tmp_path / "negative.wav", 1, 2, struct.pack("<h", -30000) * 800)
    write_frames(tmp_path / "byte.wav", 1, 1, bytes([138]) * 800)
    add_odd_chunk(tmp_path / "mono16.wav", tmp_path / "extra-chunks.wav")
    (tmp_path / "not-wav.wav").write_bytes(b"FORM\0\0\0\0AIFF")

    script = TESTS / "om_ff_markers_check.lisp"
    completed = subprocess.run(
        ["sbcl", "--script", str(script), str(MARKERS_LISP), f"{tmp_path}/"],
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert completed.stdout.endswith("ok\n")

    with wave.open(str(tmp_path / "out" / "stereo24-split-1-001.wav")) as piece:
        assert piece.getparams()[:4] == (2, 3, SAMPLE_RATE, 800)


def write_noise(path: Path, channels: int, sample_width: int) -> None:
    rng = np.random.default_rng(0)
    write_frames(path, channels, sample_width, rng.bytes(SAMPLE_RATE * channels * sample_width))


def write_frames(path: Path, channels: int, sample_width: int, frames: bytes) -> None:
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(channels)
        wav_file.setsampwidth(sample_width)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes(frames)


def add_odd_chunk(source: Path, target: Path) -> None:
    """Put a padded, odd-length chunk before the format chunk."""
    body = source.read_bytes()[12:]
    chunk = b"note" + struct.pack("<I", 3) + b"abc\0"
    riff = b"WAVE" + chunk + body
    target.write_bytes(b"RIFF" + struct.pack("<I", len(riff)) + riff)
