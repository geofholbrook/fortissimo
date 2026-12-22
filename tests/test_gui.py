import subprocess
import sys
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")

from fortissimo.audio import Audio, write_wav
from fortissimo.gui import NotesGui
from fortissimo.pipeline import NotesParams


def test_ff_gui_help_exits_zero() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "fortissimo.gui_cli", "--help"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "ff-gui" in result.stdout
    assert "notes analysis window" in result.stdout


def test_notes_gui_draws_four_lanes(tmp_path: Path) -> None:
    gui = NotesGui(sine_audio(), tmp_path / "tone.wav")
    assert gui.wave_axis.get_title() == "Waveform"
    assert gui.spec_axis.get_title() == "Spectrogram"
    assert gui.track_axis.get_title() == "Partial tracks"
    assert gui.note_axis.get_title() == "Notes"
    assert set(gui.sliders) == {
        "fa",
        "death_db",
        "max_partials",
        "min_length",
        "amp_threshold_db",
        "density",
    }
    output = tmp_path / "gui.png"
    gui.figure.savefig(output)
    assert output.is_file()
    assert output.stat().st_size > 0


def test_amp_threshold_slider_redraws_notes_only(tmp_path: Path) -> None:
    gui = NotesGui(three_sine_audio(), tmp_path / "three.wav")
    first_notes = len(gui.pipeline.notes or [])
    update = gui.apply_params(NotesParams(amp_threshold_db=-20.0))

    assert update.stft is False
    assert update.tracks is False
    assert update.notes is True
    assert gui.pipeline.stft_computes == 1
    assert gui.pipeline.track_computes == 1
    assert len(gui.pipeline.notes or []) < first_notes


def sine_audio() -> Audio:
    sample_rate = 44100
    time = np.arange(sample_rate) / sample_rate
    samples = 0.5 * np.sin(2.0 * np.pi * 440.0 * time)
    return Audio(samples=samples, sample_rate=sample_rate)


def three_sine_audio() -> Audio:
    sample_rate = 44100
    time = np.arange(sample_rate) / sample_rate
    samples = (
        0.5 * np.sin(2.0 * np.pi * 440.0 * time)
        + 0.4 * np.sin(2.0 * np.pi * 880.0 * time)
        + 0.02 * np.sin(2.0 * np.pi * 1760.0 * time)
    )
    return Audio(samples=samples, sample_rate=sample_rate)
