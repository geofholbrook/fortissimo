import subprocess
import sys
from pathlib import Path

import numpy as np

from fortissimo.audio import Audio, write_wav
from fortissimo.cli import main


def test_help_exits_zero() -> None:
    result = run_cli("--help")
    assert result.returncode == 0
    assert "fortissimo" in result.stdout
    assert "Offline FFT analysis and resynthesis." in result.stdout
    assert "info" in result.stdout
    assert "analyze" in result.stdout
    assert "resynth" in result.stdout
    assert "plot" in result.stdout


def test_module_help_exits_zero() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "fortissimo", "--help"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "usage: fortissimo" in result.stdout
    assert "info" in result.stdout
    assert "analyze" in result.stdout
    assert "resynth" in result.stdout
    assert "plot" in result.stdout


def test_version_exits_zero() -> None:
    result = run_cli("--version")
    assert result.returncode == 0
    assert result.stdout.strip() == "fortissimo 0.0.0"


def test_fo_alias_help_exits_zero() -> None:
    result = subprocess.run(
        [cli_executable("fo"), "--help"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "info" in result.stdout


def test_main_help_exits_zero() -> None:
    try:
        main(["--help"])
    except SystemExit as exc:
        assert exc.code == 0
    else:
        raise AssertionError("--help should exit")


def test_info_reports_wav_stats(tmp_path: Path) -> None:
    wav_path = tmp_path / "tone.wav"
    write_wav(wav_path, sine_audio())

    result = run_cli("info", str(wav_path))

    assert result.returncode == 0
    assert "sample_rate: 44100" in result.stdout
    assert "samples: 11025" in result.stdout
    assert "duration: 0.250000 s" in result.stdout
    assert "peak:" in result.stdout


def test_analyze_writes_npz(tmp_path: Path) -> None:
    wav_path = tmp_path / "tone.wav"
    npz_path = tmp_path / "tone.npz"
    write_wav(wav_path, sine_audio())

    result = run_cli("analyze", str(wav_path), "-o", str(npz_path))

    assert result.returncode == 0
    assert npz_path.is_file()
    assert "frames:" in result.stdout
    assert f"wrote: {npz_path}" in result.stdout


def test_resynth_writes_wav(tmp_path: Path) -> None:
    wav_path = tmp_path / "tone.wav"
    npz_path = tmp_path / "tone.npz"
    out_path = tmp_path / "tone-resynth.wav"
    write_wav(wav_path, sine_audio())

    analyze_result = run_cli("analyze", str(wav_path), "-o", str(npz_path))
    resynth_result = run_cli("resynth", str(npz_path), "-o", str(out_path))

    assert analyze_result.returncode == 0
    assert resynth_result.returncode == 0
    assert out_path.is_file()
    assert f"wrote: {out_path}" in resynth_result.stdout


def test_plot_writes_waveform_and_spectrogram(tmp_path: Path) -> None:
    wav_path = tmp_path / "tone.wav"
    write_wav(wav_path, sine_audio())

    result = run_cli("plot", str(wav_path))

    waveform_path = tmp_path / "tone-waveform.png"
    spectrogram_path = tmp_path / "tone-spectrogram.png"
    assert result.returncode == 0
    assert waveform_path.is_file()
    assert spectrogram_path.is_file()
    assert waveform_path.stat().st_size > 0
    assert spectrogram_path.stat().st_size > 0


def test_info_missing_file_fails_clearly(tmp_path: Path) -> None:
    missing = tmp_path / "missing.wav"
    result = run_cli("info", str(missing))

    assert result.returncode != 0
    assert "file not found" in result.stderr
    assert str(missing) in result.stderr


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [cli_executable(), *args],
        check=False,
        capture_output=True,
        text=True,
    )


def cli_executable(name: str = "fortissimo") -> str:
    candidate = Path(sys.executable).with_name(name)
    if candidate.exists():
        return str(candidate)
    return name


def sine_audio() -> Audio:
    sample_rate = 44100
    n_samples = 11025
    time = np.arange(n_samples) / sample_rate
    samples = 0.5 * np.sin(2.0 * np.pi * 440.0 * time)
    return Audio(samples=samples, sample_rate=sample_rate)
