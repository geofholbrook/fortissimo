import os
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
    assert "analyze-group-delay" in result.stdout
    assert "transients" in result.stdout
    assert "select-transients" in result.stdout
    assert "resynth" in result.stdout
    assert "stretch" in result.stdout
    assert "shift" in result.stdout
    assert "gain" in result.stdout
    assert "filter" in result.stdout
    assert "peaks" in result.stdout
    assert "spectrum" in result.stdout
    assert "modres" in result.stdout
    assert "reson-synth" in result.stdout
    assert "track" in result.stdout
    assert "notes" in result.stdout
    assert "additive" in result.stdout
    assert "f0" in result.stdout
    assert "harmonic" in result.stdout
    assert "edit" in result.stdout
    assert "split" in result.stdout
    assert "join" in result.stdout
    assert "plot" not in result.stdout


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
    assert "analyze-group-delay" in result.stdout
    assert "transients" in result.stdout
    assert "select-transients" in result.stdout
    assert "resynth" in result.stdout
    assert "stretch" in result.stdout
    assert "shift" in result.stdout
    assert "gain" in result.stdout
    assert "filter" in result.stdout
    assert "peaks" in result.stdout
    assert "spectrum" in result.stdout
    assert "modres" in result.stdout
    assert "reson-synth" in result.stdout
    assert "notes" in result.stdout
    assert "f0" in result.stdout
    assert "edit" in result.stdout


def test_version_exits_zero() -> None:
    result = run_cli("--version")
    assert result.returncode == 0
    assert result.stdout.strip() == "fortissimo 0.0.4"


def test_ff_executable_uses_the_built_kernel_when_the_server_is_down(tmp_path: Path) -> None:
    binary = tmp_path / "fortissimo"
    binary.write_text("#!/bin/sh\nprintf 'built %s\\n' \"$1\"\n")
    binary.chmod(0o755)
    env = os.environ.copy()
    env["FORTISSIMO_BIN"] = str(binary)
    env["FORTISSIMO_DEV_URL"] = "http://127.0.0.1:1"
    result = subprocess.run(
        [cli_executable("ff"), "--version"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0
    assert result.stdout == "built --version\n"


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


def test_analyze_group_delay_and_transients_write_files(tmp_path: Path) -> None:
    wav_path = tmp_path / "click.wav"
    cache_path = tmp_path / "click.group-delay.npz"
    wav_markers = tmp_path / "click.transients.txt"
    cache_markers = tmp_path / "cached.transients.txt"
    selected_path = tmp_path / "selected.txt"
    empty_path = tmp_path / "empty.txt"
    write_wav(wav_path, click_audio())

    cache_result = run_cli("analyze-group-delay", str(wav_path), "-o", str(cache_path))
    wav_result = run_cli("transients", str(wav_path), "-o", str(wav_markers))
    cached_result = run_cli("transients", str(cache_path), "-o", str(cache_markers))
    selected_result = run_cli(
        "select-transients",
        str(wav_markers),
        "--keep-ratio",
        "1",
        "-o",
        str(selected_path),
    )
    empty_result = run_cli(
        "select-transients",
        str(wav_markers),
        "--keep-ratio",
        "0",
        "-o",
        str(empty_path),
    )
    bad_result = run_cli("select-transients", str(wav_markers), "--keep-ratio", "1.5")

    assert cache_result.returncode == 0
    assert wav_result.returncode == 0
    assert cached_result.returncode == 0
    assert selected_result.returncode == 0
    assert empty_result.returncode == 0
    assert cache_path.is_file()
    assert wav_markers.read_text().startswith("# time strength")
    assert cache_markers.read_text() == wav_markers.read_text()
    assert selected_path.read_text() == wav_markers.read_text()
    assert empty_path.read_text() == "# time strength\n"
    assert "transients:" in wav_result.stdout
    assert bad_result.returncode != 0
    assert "keep-ratio" in bad_result.stderr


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


def test_cli_import_does_not_load_matplotlib() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import fortissimo.cli, sys; raise SystemExit(0 if 'matplotlib' not in sys.modules else 1)",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0


def test_f0_prints_average_and_writes_text(tmp_path: Path) -> None:
    wav_path = tmp_path / "harmonic.wav"
    f0_path = tmp_path / "harmonic.f0.txt"
    write_wav(wav_path, harmonic_audio())

    result = run_cli("f0", str(wav_path), "-o", str(f0_path))

    assert result.returncode == 0
    assert "average_f0:" in result.stdout
    assert "median_f0:" in result.stdout
    assert "Hz" in result.stdout
    average = float(result.stdout.split("average_f0:")[1].split()[0])
    median = float(result.stdout.split("median_f0:")[1].split()[0])
    assert abs(average - 220.0) <= 2.0
    assert abs(median - 220.0) <= 2.0
    assert f0_path.is_file()
    text = f0_path.read_text()
    assert text.startswith("# time f0")
    assert "220." in text or "219." in text or "221." in text


def test_peaks_and_track_write_readable_text(tmp_path: Path) -> None:
    wav_path = tmp_path / "tone.wav"
    peaks_path = tmp_path / "tone.peaks.txt"
    tracks_path = tmp_path / "tone.tracks.txt"
    write_wav(wav_path, sine_audio())

    peaks_result = run_cli("peaks", str(wav_path), "-o", str(peaks_path))
    track_result = run_cli("track", str(wav_path), "-o", str(tracks_path))

    assert peaks_result.returncode == 0
    assert track_result.returncode == 0
    assert peaks_path.read_text().startswith("# fortissimo-peaks")
    assert "frequency" in peaks_path.read_text()
    assert tracks_path.read_text().startswith("# fortissimo-tracks")
    assert "harmonic" in tracks_path.read_text()
    assert "peaks:" in peaks_result.stdout
    assert "tracks:" in track_result.stdout


def test_spectrum_and_modres_write_readable_text(tmp_path: Path) -> None:
    wav_path = tmp_path / "tone.wav"
    spectrum_path = tmp_path / "tone.spectrum.txt"
    modres_path = tmp_path / "tone.modres.txt"
    write_wav(wav_path, decaying_audio())

    spectrum_result = run_cli("spectrum", str(wav_path), "-o", str(spectrum_path))
    modres_result = run_cli("modres", str(wav_path), "-o", str(modres_path))

    assert spectrum_result.returncode == 0
    assert modres_result.returncode == 0
    spectrum_text = spectrum_path.read_text()
    modres_text = modres_path.read_text()
    assert spectrum_text.startswith("# fortissimo-spectrum")
    assert "# frequency amplitude" in spectrum_text
    assert "time" not in spectrum_text.splitlines()[1]
    assert modres_text.startswith("# fortissimo-modres")
    assert "# frequency amplitude bandwidth" in modres_text
    assert "time" not in modres_text.splitlines()[1]
    assert "partials:" in spectrum_result.stdout
    assert "resonances:" in modres_result.stdout


def test_spectrum_om_chord_writes_openmusic_chord(tmp_path: Path) -> None:
    wav_path = tmp_path / "tone.wav"
    omi_path = tmp_path / "tone.omi"
    write_wav(wav_path, sine_audio())

    result = run_cli(
        "spectrum",
        str(wav_path),
        "--format",
        "om-chord",
        "-o",
        str(omi_path),
    )

    assert result.returncode == 0
    assert omi_path.is_file()
    text = omi_path.read_text()
    assert "(make-instance (quote chord) " in text
    assert "chord-seq" not in text
    assert ":lmidic" in text
    assert ":ldur (quote (1000))" in text
    assert "partials:" in result.stdout
    assert f"wrote: {omi_path}" in result.stdout


def test_spectrum_om_chord_defaults_to_omi_path(tmp_path: Path) -> None:
    wav_path = tmp_path / "tone.wav"
    write_wav(wav_path, sine_audio())

    result = run_cli("spectrum", str(wav_path), "--format", "om-chord")

    assert result.returncode == 0
    assert (tmp_path / "tone.omi").is_file()
    assert f"wrote: {tmp_path / 'tone.omi'}" in result.stdout


def test_reson_synth_writes_wav(tmp_path: Path) -> None:
    wav_path = tmp_path / "tone.wav"
    model_path = tmp_path / "tone.modres.txt"
    out_path = tmp_path / "tone-reson.wav"
    write_wav(wav_path, decaying_audio())

    model_result = run_cli("modres", str(wav_path), "-o", str(model_path))
    synth_result = run_cli("reson-synth", str(model_path), "-o", str(out_path))

    assert model_result.returncode == 0
    assert synth_result.returncode == 0
    assert out_path.is_file()
    assert "resonances:" in synth_result.stdout
    assert "duration:" in synth_result.stdout
    assert f"wrote: {out_path}" in synth_result.stdout


def test_notes_writes_openmusic_chord_seq(tmp_path: Path) -> None:
    wav_path = tmp_path / "tone.wav"
    omi_path = tmp_path / "tone.omi"
    write_wav(wav_path, sine_audio())

    result = run_cli("notes", str(wav_path), "-o", str(omi_path))

    assert result.returncode == 0
    assert omi_path.is_file()
    text = omi_path.read_text()
    assert "chord-seq" in text
    assert ":lmidic" in text
    assert "notes: 1" in result.stdout
    assert "midic_min:" in result.stdout
    assert f"wrote: {omi_path}" in result.stdout


def test_notes_keeps_a_quiet_sine(tmp_path: Path) -> None:
    wav_path = tmp_path / "quiet.wav"
    omi_path = tmp_path / "quiet.omi"
    write_wav(wav_path, quiet_sine_audio())

    result = run_cli("notes", str(wav_path), "-o", str(omi_path))

    assert result.returncode == 0
    assert "notes: 1" in result.stdout


def test_notes_amp_threshold_drops_a_weak_partial(tmp_path: Path) -> None:
    wav_path = tmp_path / "three.wav"
    loose_path = tmp_path / "loose.omi"
    strict_path = tmp_path / "strict.omi"
    write_wav(wav_path, three_sine_audio())

    loose = run_cli("notes", str(wav_path), "--amp-threshold", "-80", "-o", str(loose_path))
    strict = run_cli("notes", str(wav_path), "--amp-threshold", "-20", "-o", str(strict_path))

    assert loose.returncode == 0
    assert strict.returncode == 0
    assert note_count(loose.stdout) > note_count(strict.stdout)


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


def note_count(stdout: str) -> int:
    for line in stdout.splitlines():
        if line.startswith("notes:"):
            return int(line.split(":", 1)[1])
    raise AssertionError("notes count missing")


def click_audio() -> Audio:
    samples = np.zeros(44100, dtype=np.float64)
    samples[11025:11089] = 0.9
    return Audio(samples=samples, sample_rate=44100)


def sine_audio() -> Audio:
    sample_rate = 44100
    n_samples = 11025
    time = np.arange(n_samples) / sample_rate
    samples = 0.5 * np.sin(2.0 * np.pi * 440.0 * time)
    return Audio(samples=samples, sample_rate=sample_rate)


def quiet_sine_audio() -> Audio:
    sample_rate = 44100
    n_samples = 11025
    time = np.arange(n_samples) / sample_rate
    samples = 0.002 * np.sin(2.0 * np.pi * 440.0 * time)
    return Audio(samples=samples, sample_rate=sample_rate)


def three_sine_audio() -> Audio:
    sample_rate = 44100
    n_samples = 44100
    time = np.arange(n_samples) / sample_rate
    samples = (
        0.5 * np.sin(2.0 * np.pi * 440.0 * time)
        + 0.4 * np.sin(2.0 * np.pi * 880.0 * time)
        + 0.02 * np.sin(2.0 * np.pi * 1760.0 * time)
    )
    return Audio(samples=samples, sample_rate=sample_rate)


def decaying_audio() -> Audio:
    sample_rate = 44100
    n_samples = 44100
    time = np.arange(n_samples) / sample_rate
    samples = 0.5 * np.sin(2.0 * np.pi * 440.0 * time) * np.exp(-8.0 * time)
    return Audio(samples=samples, sample_rate=sample_rate)


def harmonic_audio() -> Audio:
    sample_rate = 44100
    n_samples = 44100
    time = np.arange(n_samples) / sample_rate
    samples = np.zeros_like(time)
    for harmonic, amplitude in [(1, 0.45), (2, 0.25), (3, 0.15), (4, 0.1)]:
        samples += amplitude * np.sin(2.0 * np.pi * harmonic * 220.0 * time)
    return Audio(samples=samples, sample_rate=sample_rate)
