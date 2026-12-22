"""Turn partial tracks into notes and OpenMusic chord-seq files."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from fortissimo.tracks import Track

DEFAULT_AMP_THRESHOLD_DB = -40.0
A4_HZ = 440.0
A4_MIDIC = 6900
VELOCITY_MIN = 50
VELOCITY_MAX = 127


@dataclass
class Note:
    onset: float
    duration: float
    frequency: float
    amplitude: float
    midic: int
    velocity: int = VELOCITY_MAX


@dataclass
class ChordSeq:
    lmidic: list[list[int]]
    lonset: list[int]
    ldur: list[list[int]]
    lvel: list[list[int]]
    loffset: list[list[int]]
    lchan: list[list[int]]
    legato: int = 0
    approx: int = 2


def tracks_to_notes(tracks: list[Track], hop_seconds: float) -> list[Note]:
    notes: list[Note] = []
    for track in tracks:
        if track.points:
            notes.append(track_to_note(track, hop_seconds))
    return notes


def thin_notes(
    notes: list[Note],
    file_duration: float,
    amp_threshold_db: float | None = DEFAULT_AMP_THRESHOLD_DB,
    density: float | None = None,
) -> list[Note]:
    kept = list(notes)
    if amp_threshold_db is not None:
        kept = filter_by_amplitude(kept, amp_threshold_db)
    if density is not None:
        kept = filter_by_density(kept, file_duration, density)
    return assign_velocities(kept)


def notes_from_tracks(
    tracks: list[Track],
    hop_seconds: float,
    file_duration: float,
    amp_threshold_db: float | None = DEFAULT_AMP_THRESHOLD_DB,
    density: float | None = None,
) -> list[Note]:
    return thin_notes(
        tracks_to_notes(tracks, hop_seconds),
        file_duration,
        amp_threshold_db=amp_threshold_db,
        density=density,
    )


def notes_to_chord_seq(notes: list[Note]) -> ChordSeq:
    grouped = group_notes_by_onset(notes)
    lmidic: list[list[int]] = []
    lonset: list[int] = []
    ldur: list[list[int]] = []
    lvel: list[list[int]] = []
    loffset: list[list[int]] = []
    lchan: list[list[int]] = []
    end_ms = 0
    for onset_ms, chord_notes in grouped:
        lmidic.append([note.midic for note in chord_notes])
        lonset.append(onset_ms)
        durations = [max(1, int(round(note.duration * 1000.0))) for note in chord_notes]
        ldur.append(durations)
        lvel.append([note.velocity for note in chord_notes])
        loffset.append([0] * len(chord_notes))
        lchan.append([1] * len(chord_notes))
        end_ms = max(end_ms, onset_ms + max(durations))
    lonset.append(end_ms)
    return ChordSeq(
        lmidic=lmidic,
        lonset=lonset,
        ldur=ldur,
        lvel=lvel,
        loffset=loffset,
        lchan=lchan,
    )


def save_chord_seq(path: str | Path, notes: list[Note]) -> None:
    chord_seq = notes_to_chord_seq(notes)
    Path(path).write_text(chord_seq_omi(chord_seq))


def frequency_to_midic(frequency: float) -> int:
    if frequency <= 0.0:
        raise ValueError("frequency must be positive")
    return int(round(A4_MIDIC + 1200.0 * math.log2(frequency / A4_HZ)))


def track_to_note(track: Track, hop_seconds: float) -> Note:
    frequencies = [point.frequency for point in track.points]
    amplitudes = [point.amplitude for point in track.points]
    frequency = sum(frequencies) / len(frequencies)
    duration = track.duration if track.duration > 0.0 else hop_seconds
    return Note(
        onset=track.start,
        duration=duration,
        frequency=frequency,
        amplitude=sum(amplitudes) / len(amplitudes),
        midic=frequency_to_midic(frequency),
    )


def filter_by_amplitude(notes: list[Note], amp_threshold_db: float) -> list[Note]:
    if not notes:
        return []
    peak = max(note.amplitude for note in notes)
    if peak <= 0.0:
        return []
    kept: list[Note] = []
    for note in notes:
        if note.amplitude <= 0.0:
            continue
        amplitude_db = 20.0 * math.log10(note.amplitude / peak)
        if amplitude_db >= amp_threshold_db:
            kept.append(note)
    return kept


def filter_by_density(notes: list[Note], file_duration: float, density: float) -> list[Note]:
    if density < 0.0:
        raise ValueError("density must be non-negative")
    if file_duration <= 0.0:
        raise ValueError("file duration must be positive")
    target = int(round(density * file_duration))
    if target <= 0:
        return []
    if len(notes) <= target:
        return list(notes)
    ranked = sorted(notes, key=lambda note: note.amplitude, reverse=True)
    return ranked[:target]


def assign_velocities(notes: list[Note]) -> list[Note]:
    if not notes:
        return []
    amplitudes = [note.amplitude for note in notes]
    lowest = min(amplitudes)
    highest = max(amplitudes)
    assigned: list[Note] = []
    for note in notes:
        assigned.append(
            Note(
                onset=note.onset,
                duration=note.duration,
                frequency=note.frequency,
                amplitude=note.amplitude,
                midic=note.midic,
                velocity=scale_velocity(note.amplitude, lowest, highest),
            )
        )
    return assigned


def scale_velocity(amplitude: float, lowest: float, highest: float) -> int:
    if highest <= lowest:
        return VELOCITY_MAX
    fraction = (amplitude - lowest) / (highest - lowest)
    return int(round(VELOCITY_MIN + fraction * (VELOCITY_MAX - VELOCITY_MIN)))


def group_notes_by_onset(notes: list[Note]) -> list[tuple[int, list[Note]]]:
    ordered = sorted(notes, key=lambda note: (note.onset, note.midic))
    groups: list[tuple[int, list[Note]]] = []
    for note in ordered:
        onset_ms = int(round(note.onset * 1000.0))
        if groups and groups[-1][0] == onset_ms:
            groups[-1][1].append(note)
        else:
            groups.append((onset_ms, [note]))
    return groups


def chord_seq_omi(chord_seq: ChordSeq) -> str:
    payload = (
        "(let ((newobj (when (find-class (quote chord-seq) nil) "
        "(make-instance (quote chord-seq) "
        f":lmidic (quote {lisp_list(chord_seq.lmidic)}) "
        f":lonset (quote {lisp_list(chord_seq.lonset)}) "
        f":ldur (quote {lisp_list(chord_seq.ldur)}) "
        f":lvel (quote {lisp_list(chord_seq.lvel)}) "
        f":loffset (quote {lisp_list(chord_seq.loffset)}) "
        f":lchan (quote {lisp_list(chord_seq.lchan)}) "
        f":legato {chord_seq.legato} "
        f":approx {chord_seq.approx})))) "
        "(load-port-info newobj (quote nil)) "
        "(init-mus-color newobj (quote nil)) "
        "(set-extra-pairs newobj (quote nil)) "
        "(set-patch-pairs newobj (quote nil)) "
        "(set-name newobj nil) "
        "(set-tonalite newobj nil) "
        "newobj)"
    )
    return (
        ";fileheader\n"
        '; (6.19 :inst 0 0 0 "doc" 183)\n'
        ";endfileheader\n"
        "(in-package :om)"
        f'(setf *instance-to-load* (omng-make-new-instance {payload} "instance"))\n'
    )


def lisp_list(value: object) -> str:
    if isinstance(value, list):
        return "(" + " ".join(lisp_list(item) for item in value) + ")"
    return str(value)
