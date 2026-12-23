import numpy as np

from fortissimo.audio import Audio
from fortissimo.pipeline import NotesParams, NotesPipeline

SAMPLE_RATE = 44100
DURATION = 1.0


def test_pending_reports_only_the_stages_that_will_change() -> None:
    pipeline = NotesPipeline(sine_audio(440.0))
    pipeline.update()

    notes_only = pipeline.pending(NotesParams(amp_threshold_db=-20.0))
    assert notes_only.stft is False
    assert notes_only.tracks is False
    assert notes_only.notes is True

    tracks = pipeline.pending(NotesParams(death_db=-20.0))
    assert tracks.stft is False
    assert tracks.tracks is True
    assert tracks.notes is True

    stft = pipeline.pending(NotesParams(fa=80.0))
    assert stft.stft is True
    assert stft.tracks is True
    assert stft.notes is True


def test_amp_threshold_reuses_stft_and_tracks() -> None:
    pipeline = NotesPipeline(three_sine_audio())
    pipeline.update()
    first_notes = list(pipeline.notes or [])
    update = pipeline.update(NotesParams(amp_threshold_db=-20.0))

    assert update.stft is False
    assert update.tracks is False
    assert update.notes is True
    assert pipeline.stft_computes == 1
    assert pipeline.track_computes == 1
    assert pipeline.note_computes == 2
    assert pipeline.notes is not None
    assert len(pipeline.notes) < len(first_notes)


def test_density_reuses_stft_and_tracks() -> None:
    pipeline = NotesPipeline(harmonic_audio())
    pipeline.update()
    update = pipeline.update(NotesParams(density=2.0))

    assert update.stft is False
    assert update.tracks is False
    assert update.notes is True
    assert pipeline.stft_computes == 1
    assert pipeline.track_computes == 1
    assert pipeline.notes is not None
    assert len(pipeline.notes) <= 2


def test_death_db_retracks_without_recomputing_stft() -> None:
    pipeline = NotesPipeline(sine_audio(440.0))
    pipeline.update()
    update = pipeline.update(NotesParams(death_db=-20.0))

    assert update.stft is False
    assert update.tracks is True
    assert update.notes is True
    assert pipeline.stft_computes == 1
    assert pipeline.track_computes == 2
    assert pipeline.note_computes == 2


def test_fa_recomputes_every_stage() -> None:
    pipeline = NotesPipeline(sine_audio(440.0))
    pipeline.update()
    update = pipeline.update(NotesParams(fa=80.0))

    assert update.stft is True
    assert update.tracks is True
    assert update.notes is True
    assert pipeline.stft_computes == 2
    assert pipeline.track_computes == 2
    assert pipeline.note_computes == 2


def test_candidate_notes_stay_available_after_tracking() -> None:
    pipeline = NotesPipeline(three_sine_audio())
    pipeline.update()
    assert pipeline.candidate_notes is not None
    assert pipeline.notes is not None
    assert len(pipeline.candidate_notes) >= len(pipeline.notes)


def test_unchanged_params_reuse_every_stage() -> None:
    pipeline = NotesPipeline(sine_audio(440.0))
    pipeline.update()
    update = pipeline.update(NotesParams())

    assert update.stft is False
    assert update.tracks is False
    assert update.notes is False
    assert pipeline.stft_computes == 1
    assert pipeline.track_computes == 1
    assert pipeline.note_computes == 1


def sine_audio(frequency: float) -> Audio:
    time = timeline()
    samples = 0.5 * np.sin(2.0 * np.pi * frequency * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def three_sine_audio() -> Audio:
    time = timeline()
    samples = (
        0.5 * np.sin(2.0 * np.pi * 440.0 * time)
        + 0.4 * np.sin(2.0 * np.pi * 880.0 * time)
        + 0.02 * np.sin(2.0 * np.pi * 1760.0 * time)
    )
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def harmonic_audio() -> Audio:
    time = timeline()
    samples = np.zeros_like(time)
    for harmonic, amplitude in [(1, 0.45), (2, 0.25), (3, 0.15), (4, 0.1)]:
        samples += amplitude * np.sin(2.0 * np.pi * harmonic * 220.0 * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def timeline() -> np.ndarray:
    n_samples = int(SAMPLE_RATE * DURATION)
    return np.arange(n_samples) / SAMPLE_RATE
