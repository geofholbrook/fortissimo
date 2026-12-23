"""Cached STFT, partial tracking, and note selection for interactive analysis."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from fortissimo.audio import Audio
from fortissimo.notes import DEFAULT_AMP_THRESHOLD_DB, Note, notes_from_tracks, tracks_to_notes
from fortissimo.peaks import DEFAULT_DEATH_DB, find_peaks
from fortissimo.stft import DEFAULT_FA, Stft, analysis_sizes, analyze, sine_magnitude_reference
from fortissimo.tracks import DEFAULT_MAX_PARTIALS, DEFAULT_MIN_LENGTH, Track, track_peaks


@dataclass(frozen=True)
class NotesParams:
    fa: float = DEFAULT_FA
    death_db: float = DEFAULT_DEATH_DB
    max_partials: int = DEFAULT_MAX_PARTIALS
    min_length: float = DEFAULT_MIN_LENGTH
    amp_threshold_db: float | None = DEFAULT_AMP_THRESHOLD_DB
    density: float | None = None


@dataclass(frozen=True)
class PipelineUpdate:
    stft: bool
    tracks: bool
    notes: bool


class NotesPipeline:
    def __init__(self, audio: Audio, params: NotesParams | None = None) -> None:
        self.audio = audio
        self.params = params or NotesParams()
        self.stft: Stft | None = None
        self.tracks: list[Track] | None = None
        self.candidate_notes: list[Note] | None = None
        self.notes: list[Note] | None = None
        self.stft_computes = 0
        self.track_computes = 0
        self.note_computes = 0
        self._stft_fa: float | None = None
        self._track_key: tuple[float, float, int, float] | None = None
        self._note_key: tuple[float | None, float | None] | None = None

    def pending(self, params: NotesParams) -> PipelineUpdate:
        validate_params(params)
        stft_changed = self.stft is None or self._stft_fa != params.fa
        track_key = (params.fa, params.death_db, params.max_partials, params.min_length)
        tracks_changed = stft_changed or self.tracks is None or self._track_key != track_key
        note_key = (params.amp_threshold_db, params.density)
        notes_changed = tracks_changed or self.notes is None or self._note_key != note_key
        return PipelineUpdate(stft=stft_changed, tracks=tracks_changed, notes=notes_changed)

    def update(self, params: NotesParams | None = None) -> PipelineUpdate:
        if params is not None:
            self.params = params
        validate_params(self.params)
        stft_changed = self._ensure_stft()
        tracks_changed = self._ensure_tracks()
        notes_changed = self._ensure_notes()
        return PipelineUpdate(stft=stft_changed, tracks=tracks_changed, notes=notes_changed)

    def _ensure_stft(self) -> bool:
        if self.stft is not None and self._stft_fa == self.params.fa:
            return False
        window_size, fft_size, hop = analysis_sizes(self.audio.sample_rate, self.params.fa)
        self.stft = analyze(
            self.audio,
            fft_size=fft_size,
            hop=hop,
            window_size=window_size,
            window_name="blackman",
        )
        self._stft_fa = self.params.fa
        self._track_key = None
        self._note_key = None
        self.stft_computes += 1
        return True

    def _ensure_tracks(self) -> bool:
        key = (
            self.params.fa,
            self.params.death_db,
            self.params.max_partials,
            self.params.min_length,
        )
        if self.tracks is not None and self._track_key == key:
            return False
        if self.stft is None:
            raise RuntimeError("STFT must be computed before tracking")
        window_size, _fft_size, _hop = analysis_sizes(self.audio.sample_rate, self.params.fa)
        reference = sine_magnitude_reference(window_size, "blackman")
        frames = find_peaks(
            self.stft,
            max_partials=self.params.max_partials,
            death_db=self.params.death_db,
            reference=reference,
            main_lobe=True,
        )
        frame_maxima = [float(np.max(frame)) for frame in self.stft.magnitude]
        self.tracks = track_peaks(
            frames,
            min_length=self.params.min_length,
            frame_maxima=frame_maxima,
            reference=reference,
        )
        self._track_key = key
        self._note_key = None
        self.candidate_notes = tracks_to_notes(
            self.tracks,
            hop_seconds=self.stft.hop / self.audio.sample_rate,
        )
        self.track_computes += 1
        return True

    def _ensure_notes(self) -> bool:
        key = (self.params.amp_threshold_db, self.params.density)
        if self.notes is not None and self._note_key == key:
            return False
        if self.stft is None or self.tracks is None:
            raise RuntimeError("tracks must be computed before note selection")
        self.notes = notes_from_tracks(
            self.tracks,
            hop_seconds=self.stft.hop / self.audio.sample_rate,
            file_duration=self.audio.duration,
            amp_threshold_db=self.params.amp_threshold_db,
            density=self.params.density,
        )
        self._note_key = key
        self.note_computes += 1
        return True


def validate_params(params: NotesParams) -> None:
    if params.fa <= 0.0:
        raise ValueError("frequency resolution must be positive")
    if params.max_partials < 1:
        raise ValueError("max partials must be positive")
    if params.min_length < 0.0:
        raise ValueError("minimum length must be non-negative")
    if params.density is not None and params.density < 0.0:
        raise ValueError("density must be non-negative")
