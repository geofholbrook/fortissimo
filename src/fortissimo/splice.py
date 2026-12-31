"""Split a WAV file at given times, and join WAV files into one."""

from __future__ import annotations

import math
import wave
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class PcmSound:
    """Integer samples of shape (frames, channels), as stored in the file."""

    samples: np.ndarray
    sample_rate: int
    sample_width: int

    @property
    def n_frames(self) -> int:
        return int(self.samples.shape[0])

    @property
    def n_channels(self) -> int:
        return int(self.samples.shape[1])

    @property
    def format_name(self) -> str:
        channels = "1 channel" if self.n_channels == 1 else f"{self.n_channels} channels"
        return f"{channels}, {self.sample_rate} Hz, {8 * self.sample_width}-bit"


def split_file(path: str | Path, times_ms: Sequence[float]) -> list[PcmSound]:
    """Cut a file at each time. The pieces cover the whole file.

    Times at the start, at the end, or past the end make no cut.
    """
    sound = read_pcm(path)
    frames = onsets_from_times(times_ms, sound.sample_rate)
    cuts = sorted({frame for frame in frames if 0 < frame < sound.n_frames})
    return [
        PcmSound(samples, sound.sample_rate, sound.sample_width)
        for samples in np.split(sound.samples, cuts)
    ]


def join_files(
    paths: Sequence[str | Path],
    times_ms: Sequence[float] | None = None,
) -> tuple[PcmSound, list[int]]:
    """Return the joined sound and the start frame of each file.

    Without times, each file starts where the one before it ends.
    """
    if not paths:
        raise ValueError("join needs at least one sound")
    sounds = [read_pcm(path) for path in paths]
    first = sounds[0]
    for path, sound in zip(paths, sounds):
        if sound.format_name != first.format_name:
            raise ValueError(
                f"cannot join {path}: it has {sound.format_name}, "
                f"but the first sound has {first.format_name}"
            )
    if times_ms is None:
        onsets = end_to_end_onsets(sounds)
    else:
        onsets = onsets_from_times(times_ms, first.sample_rate)
        if len(onsets) != len(sounds):
            raise ValueError(f"join has {len(sounds)} sounds but {len(onsets)} times")
    return mix_sounds(sounds, onsets), onsets


def end_to_end_onsets(sounds: Sequence[PcmSound]) -> list[int]:
    onsets = []
    frame = 0
    for sound in sounds:
        onsets.append(frame)
        frame += sound.n_frames
    return onsets


def onsets_from_times(times_ms: Sequence[float], sample_rate: int) -> list[int]:
    for time in times_ms:
        if not math.isfinite(time) or time < 0:
            raise ValueError(f"expected a time in ms, 0 or later, but got {time:g}")
    return [round(time * sample_rate / 1000) for time in times_ms]


def mix_sounds(sounds: Sequence[PcmSound], onsets: Sequence[int]) -> PcmSound:
    """Add sounds together at their onset frames, limited to full scale.

    Gaps are silent. The sum uses integers, so samples that do not overlap
    are unchanged.
    """
    first = sounds[0]
    n_frames = max(onset + sound.n_frames for sound, onset in zip(sounds, onsets))
    # 32 bits leave room for 65536 overlapping 16-bit sounds.
    sum_type = np.int32 if first.sample_width <= 2 else np.int64
    mixed = np.zeros((n_frames, first.n_channels), dtype=sum_type)
    for sound, onset in zip(sounds, onsets):
        mixed[onset : onset + sound.n_frames] += sound.samples
    full_scale = 1 << (8 * first.sample_width - 1)
    np.clip(mixed, -full_scale, full_scale - 1, out=mixed)
    return PcmSound(mixed, first.sample_rate, first.sample_width)


def read_pcm(path: str | Path) -> PcmSound:
    """Read a PCM WAV with any number of channels, without scaling it."""
    if not Path(path).is_file():
        raise FileNotFoundError(f"file not found: {path}")
    try:
        with wave.open(str(path), "rb") as wav_file:
            channels = wav_file.getnchannels()
            width = wav_file.getsampwidth()
            sample_rate = wav_file.getframerate()
            data = wav_file.readframes(wav_file.getnframes())
    except (wave.Error, EOFError) as exc:
        raise ValueError(f"could not read {path} as a PCM WAV: {exc}") from exc
    if width not in (1, 2, 3, 4):
        raise ValueError(f"unsupported WAV sample width: {width} bytes")
    data = data[: len(data) - len(data) % (channels * width)]
    samples = pcm_to_int(data, width).reshape(-1, channels)
    return PcmSound(samples, sample_rate, width)


def write_pcm(path: str | Path, sound: PcmSound) -> None:
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(sound.n_channels)
        wav_file.setsampwidth(sound.sample_width)
        wav_file.setframerate(sound.sample_rate)
        wav_file.writeframes(int_to_pcm(sound.samples, sound.sample_width))


def pcm_to_int(data: bytes, width: int) -> np.ndarray:
    if width == 1:
        # 8-bit WAV samples are unsigned, centered on 128.
        return np.frombuffer(data, dtype=np.uint8).astype(np.int16) - 128
    if width == 3:
        # Put each sample in the high bytes, then shift down to extend its sign.
        padded = np.zeros((len(data) // 3, 4), dtype=np.uint8)
        padded[:, 1:] = np.frombuffer(data, dtype=np.uint8).reshape(-1, 3)
        return padded.view("<i4").reshape(-1) >> 8
    return np.frombuffer(data, dtype=f"<i{width}")


def int_to_pcm(samples: np.ndarray, width: int) -> bytes:
    if width == 1:
        return (samples + 128).astype(np.uint8).tobytes()
    if width == 3:
        as_bytes = samples.astype("<i4").reshape(-1, 1).view(np.uint8)
        return as_bytes[:, :3].tobytes()
    return samples.astype(f"<i{width}").tobytes()
