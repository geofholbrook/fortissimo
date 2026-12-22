"""Interactive notes analysis window with stacked lanes and parameter sliders."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.widgets import Slider

from fortissimo.audio import Audio
from fortissimo.pipeline import NotesParams, NotesPipeline, PipelineUpdate

LANE_LEFT = 0.07
LANE_RIGHT = 0.62
SLIDER_LEFT = 0.78
SLIDER_WIDTH = 0.18
DISPLAY_MAX_HZ = 5000.0


class NotesGui:
    def __init__(self, audio: Audio, source: str | Path) -> None:
        self.audio = audio
        self.source = Path(source)
        self.pipeline = NotesPipeline(audio)
        self.pipeline.update()
        self.figure = plt.figure(figsize=(14, 9))
        self.figure.canvas.manager.set_window_title(f"ff-gui {self.source.name}")
        self.wave_axis, self.spec_axis, self.track_axis, self.note_axis = self._make_lanes()
        self.sliders = self._make_sliders()
        self.status = self.figure.text(0.78, 0.08, "", fontsize=9, va="bottom")
        self._draw_waveform()
        self._draw_spectrogram()
        self._draw_tracks()
        self._draw_notes()
        self._update_status()
        self.figure.canvas.mpl_connect("button_release_event", self._on_mouse_release)

    def show(self) -> None:
        plt.show()

    def apply_params(self, params: NotesParams) -> PipelineUpdate:
        pending = self.pipeline.pending(params)
        if pending.stft or pending.tracks or pending.notes:
            self._show_busy(pending)
        update = self.pipeline.update(params)
        if update.stft:
            self._draw_spectrogram()
        if update.tracks:
            self._draw_tracks()
        if update.notes:
            self._draw_notes()
        if update.stft or update.tracks or update.notes:
            self._update_status()
            self.figure.canvas.draw_idle()
        return update

    def _make_lanes(self):
        grid = self.figure.add_gridspec(
            4,
            1,
            left=LANE_LEFT,
            right=LANE_RIGHT,
            top=0.95,
            bottom=0.07,
            hspace=0.28,
        )
        wave_axis = self.figure.add_subplot(grid[0])
        spec_axis = self.figure.add_subplot(grid[1], sharex=wave_axis)
        track_axis = self.figure.add_subplot(grid[2], sharex=wave_axis)
        note_axis = self.figure.add_subplot(grid[3], sharex=wave_axis)
        return wave_axis, spec_axis, track_axis, note_axis

    def _make_sliders(self) -> dict[str, Slider]:
        specs = [
            ("fa", "fa", 10.0, 200.0, self.pipeline.params.fa, 1.0),
            ("death_db", "death", -90.0, -10.0, self.pipeline.params.death_db, 1.0),
            ("max_partials", "partials", 1.0, 80.0, float(self.pipeline.params.max_partials), 1.0),
            ("min_length", "min s", 0.0, 0.2, self.pipeline.params.min_length, 0.001),
            (
                "amp_threshold_db",
                "amp dB",
                -80.0,
                0.0,
                float(self.pipeline.params.amp_threshold_db or -40.0),
                1.0,
            ),
            ("density", "density", 0.0, 40.0, 0.0, 0.5),
        ]
        sliders: dict[str, Slider] = {}
        top = 0.90
        height = 0.035
        gap = 0.055
        for index, (name, label, low, high, initial, step) in enumerate(specs):
            axis = self.figure.add_axes(
                [SLIDER_LEFT, top - index * gap, SLIDER_WIDTH, height]
            )
            sliders[name] = Slider(
                axis,
                label,
                low,
                high,
                valinit=initial,
                valstep=step,
            )
        return sliders

    def _on_mouse_release(self, _event) -> None:
        self.apply_params(self._params_from_sliders())

    def _params_from_sliders(self) -> NotesParams:
        density_value = float(self.sliders["density"].val)
        return NotesParams(
            fa=float(self.sliders["fa"].val),
            death_db=float(self.sliders["death_db"].val),
            max_partials=int(round(self.sliders["max_partials"].val)),
            min_length=float(self.sliders["min_length"].val),
            amp_threshold_db=float(self.sliders["amp_threshold_db"].val),
            density=None if density_value <= 0.0 else density_value,
        )

    def _show_busy(self, pending: PipelineUpdate) -> None:
        if pending.stft:
            self._show_lane_busy(self.spec_axis, "Spectrogram")
        if pending.tracks:
            self._show_lane_busy(self.track_axis, "Partial tracks")
        if pending.notes:
            self._show_lane_busy(self.note_axis, "Notes")
        self.status.set_text("calculating...")
        self.figure.canvas.draw()
        self.figure.canvas.flush_events()

    def _show_lane_busy(self, axis, title: str) -> None:
        axis.clear()
        axis.set_title(title)
        axis.set_xticks([])
        axis.set_yticks([])
        axis.text(
            0.5,
            0.5,
            "Calculating...",
            ha="center",
            va="center",
            transform=axis.transAxes,
            fontsize=12,
        )

    def _draw_waveform(self) -> None:
        axis = self.wave_axis
        axis.clear()
        times = np.arange(self.audio.n_samples) / self.audio.sample_rate
        axis.plot(times, self.audio.samples, color="black", linewidth=0.6)
        axis.set_ylabel("Amplitude")
        axis.set_title("Waveform")
        axis.set_xlim(0.0, max(self.audio.duration, 1.0 / self.audio.sample_rate))

    def _draw_spectrogram(self) -> None:
        axis = self.spec_axis
        axis.clear()
        stft = self.pipeline.stft
        if stft is None:
            return
        magnitude_db = 20.0 * np.log10(np.maximum(stft.magnitude.T, 1e-12))
        axis.imshow(
            magnitude_db,
            origin="lower",
            aspect="auto",
            extent=[
                float(stft.times[0]) if stft.n_frames else 0.0,
                float(stft.times[-1]) if stft.n_frames else 0.0,
                0.0,
                stft.sample_rate / 2.0,
            ],
            cmap="magma",
        )
        axis.set_ylabel("Frequency (Hz)")
        axis.set_title("Spectrogram")
        axis.set_xlim(0.0, max(self.audio.duration, 1.0 / self.audio.sample_rate))
        axis.set_ylim(0.0, min(DISPLAY_MAX_HZ, self.audio.sample_rate / 2.0))

    def _draw_tracks(self) -> None:
        axis = self.track_axis
        axis.clear()
        tracks = self.pipeline.tracks or []
        for track in tracks:
            if not track.points:
                continue
            times = [point.time for point in track.points]
            frequencies = [point.frequency for point in track.points]
            axis.plot(times, frequencies, linewidth=0.8)
        axis.set_ylabel("Frequency (Hz)")
        axis.set_title("Partial tracks")
        axis.set_xlim(0.0, max(self.audio.duration, 1.0 / self.audio.sample_rate))
        axis.set_ylim(0.0, min(DISPLAY_MAX_HZ, self.audio.sample_rate / 2.0))

    def _draw_notes(self) -> None:
        axis = self.note_axis
        axis.clear()
        notes = self.pipeline.notes or []
        for note in notes:
            pitch = note.midic / 100.0
            axis.broken_barh(
                [(note.onset, max(note.duration, 0.01))],
                (pitch - 0.4, 0.8),
                facecolors="steelblue",
            )
        axis.set_xlabel("Time (s)")
        axis.set_ylabel("Pitch (MIDI)")
        axis.set_title("Notes")
        axis.set_xlim(0.0, max(self.audio.duration, 1.0 / self.audio.sample_rate))
        if notes:
            pitches = [note.midic / 100.0 for note in notes]
            axis.set_ylim(min(pitches) - 2.0, max(pitches) + 2.0)
        else:
            axis.set_ylim(0.0, 127.0)

    def _update_status(self) -> None:
        notes = self.pipeline.notes or []
        tracks = self.pipeline.tracks or []
        self.status.set_text(f"tracks: {len(tracks)}\nnotes: {len(notes)}")


def run_gui(audio: Audio, source: str | Path) -> NotesGui:
    gui = NotesGui(audio, source)
    gui.show()
    return gui
