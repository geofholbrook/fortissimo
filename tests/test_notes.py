from pathlib import Path

import numpy as np

from fortissimo.audio import Audio
from fortissimo.notes import (
    Note,
    filter_by_density,
    frequency_to_midic,
    notes_from_tracks,
    notes_to_chord,
    notes_to_chord_seq,
    save_chord,
    save_chord_seq,
    spectrum_notes,
    thin_notes,
)
from fortissimo.peaks import find_peaks
from fortissimo.stft import DEFAULT_HOP, analyze
from fortissimo.tracks import track_peaks

SAMPLE_RATE = 44100
DURATION = 1.0
HOP_SECONDS = DEFAULT_HOP / SAMPLE_RATE


def test_sine_becomes_one_note_at_6900() -> None:
    notes = notes_from_audio(sine_audio(440.0), amp_threshold_db=-40.0)
    assert len(notes) == 1
    assert abs(notes[0].midic - 6900) <= 10
    assert notes[0].duration >= 0.9 * DURATION
    assert abs(notes[0].frequency - 440.0) <= 2.0


def test_two_sines_become_two_overlapping_notes() -> None:
    notes = notes_from_audio(two_sine_audio(440.0, 1320.0), amp_threshold_db=-40.0)
    long_notes = [note for note in notes if note.duration >= 0.8]
    assert len(long_notes) >= 2
    midics = [note.midic for note in long_notes]
    assert nearest_midic(midics, frequency_to_midic(440.0)) <= 20
    assert nearest_midic(midics, frequency_to_midic(1320.0)) <= 20
    first, second = sorted(long_notes, key=lambda note: note.onset)[:2]
    assert first.onset < second.onset + second.duration
    assert second.onset < first.onset + first.duration


def test_chirp_becomes_one_average_pitch_note() -> None:
    notes = notes_from_audio(chirp_audio(), amp_threshold_db=-40.0)
    longest = max(notes, key=lambda note: note.duration)
    expected = frequency_to_midic(600.0)
    assert longest.duration >= 0.8
    assert abs(longest.midic - expected) <= 80
    assert abs(longest.frequency - 400.0) > 50.0
    assert abs(longest.frequency - 800.0) > 50.0


def test_harmonic_tone_keeps_partials_distinct() -> None:
    notes = notes_from_audio(harmonic_audio(220.0), amp_threshold_db=-40.0)
    midics = [note.midic for note in notes]
    for frequency in (220.0, 440.0, 660.0, 880.0):
        assert nearest_midic(midics, frequency_to_midic(frequency)) <= 30
    assert nearest_midic(midics, frequency_to_midic(220.0)) <= 30
    assert len([note for note in notes if note.duration >= 0.5]) >= 3


def test_amp_threshold_drops_weak_partial() -> None:
    audio = three_sine_audio()
    loose = notes_from_audio(audio, amp_threshold_db=-80.0)
    strict = notes_from_audio(audio, amp_threshold_db=-20.0)
    weak = frequency_to_midic(1760.0)
    assert nearest_midic([note.midic for note in loose], weak) <= 30
    assert nearest_midic([note.midic for note in strict], weak) > 50


def test_density_keeps_whole_file_average() -> None:
    notes = [
        Note(
            onset=0.1 * index,
            duration=0.2,
            frequency=440.0,
            amplitude=float(index + 1),
            midic=6900,
        )
        for index in range(20)
    ]
    kept = thin_notes(notes, file_duration=2.0, amp_threshold_db=None, density=5.0)
    assert len(kept) == 10
    assert min(note.amplitude for note in kept) >= 11.0
    clustered = filter_by_density(notes[:12], file_duration=2.0, density=5.0)
    assert len(clustered) == 10


def test_chord_seq_file_contains_midicents_and_onsets(tmp_path: Path) -> None:
    notes = notes_from_audio(sine_audio(440.0), amp_threshold_db=-40.0)
    chord_seq = notes_to_chord_seq(notes)
    assert abs(chord_seq.lmidic[0][0] - 6900) <= 10
    assert chord_seq.lonset[0] == int(round(notes[0].onset * 1000.0))
    assert chord_seq.ldur[0][0] >= 900
    path = tmp_path / "sine.omi"
    save_chord_seq(path, notes)
    text = path.read_text()
    assert "chord-seq" in text
    assert str(notes[0].midic) in text
    assert ":lonset" in text
    assert text.startswith(";fileheader")


def test_spectrum_chord_uses_flat_lists_and_1000_ms(tmp_path: Path) -> None:
    notes = spectrum_notes([440.0, 1320.0], [1.0, 0.25])
    chord = notes_to_chord(notes)
    assert chord.lmidic == sorted(note.midic for note in notes)
    assert chord.ldur == [1000, 1000]
    assert chord.loffset == [0, 0]
    assert chord.lchan == [1, 1]
    assert chord.lvel[0] == 127
    assert chord.lvel[1] < chord.lvel[0]
    path = tmp_path / "spectrum.omi"
    save_chord(path, notes)
    text = path.read_text()
    assert "(make-instance (quote chord) " in text
    assert "chord-seq" not in text
    assert ":lmidic (quote (" in text
    assert ":ldur (quote (1000 1000))" in text
    assert text.startswith(";fileheader")


def notes_from_audio(audio: Audio, amp_threshold_db: float | None) -> list[Note]:
    tracks = track_peaks(find_peaks(analyze(audio)))
    return notes_from_tracks(
        tracks,
        hop_seconds=HOP_SECONDS,
        file_duration=audio.duration,
        amp_threshold_db=amp_threshold_db,
    )


def two_sine_audio(first: float, second: float) -> Audio:
    time = timeline()
    samples = 0.4 * np.sin(2.0 * np.pi * first * time) + 0.4 * np.sin(2.0 * np.pi * second * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def three_sine_audio() -> Audio:
    time = timeline()
    samples = (
        0.5 * np.sin(2.0 * np.pi * 440.0 * time)
        + 0.4 * np.sin(2.0 * np.pi * 880.0 * time)
        + 0.02 * np.sin(2.0 * np.pi * 1760.0 * time)
    )
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def sine_audio(frequency: float) -> Audio:
    time = timeline()
    samples = 0.5 * np.sin(2.0 * np.pi * frequency * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def harmonic_audio(f0: float) -> Audio:
    time = timeline()
    samples = np.zeros_like(time)
    for harmonic, amplitude in [(1, 0.45), (2, 0.25), (3, 0.15), (4, 0.1)]:
        samples += amplitude * np.sin(2.0 * np.pi * harmonic * f0 * time)
    return Audio(samples=samples, sample_rate=SAMPLE_RATE)


def chirp_audio() -> Audio:
    time = timeline()
    start_hz = 400.0
    end_hz = 800.0
    phase = 2.0 * np.pi * (start_hz * time + 0.5 * (end_hz - start_hz) / DURATION * time**2)
    return Audio(samples=0.5 * np.sin(phase), sample_rate=SAMPLE_RATE)


def timeline() -> np.ndarray:
    n_samples = int(SAMPLE_RATE * DURATION)
    return np.arange(n_samples) / SAMPLE_RATE


def nearest_midic(midics: list[int], target: int) -> int:
    if not midics:
        return 10**9
    return min(abs(midic - target) for midic in midics)
