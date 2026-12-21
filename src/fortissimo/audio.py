"""Mono WAV input and output."""

from __future__ import annotations

import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

PCM_16_PEAK = 32767


@dataclass(frozen=True)
class Audio:
    samples: np.ndarray
    sample_rate: int

    @property
    def n_samples(self) -> int:
        return int(self.samples.shape[0])

    @property
    def duration(self) -> float:
        return self.n_samples / self.sample_rate

    @property
    def peak(self) -> float:
        if self.n_samples == 0:
            return 0.0
        return float(np.max(np.abs(self.samples)))


def read_wav(path: str | Path) -> Audio:
    wav_path = Path(path)
    if not wav_path.is_file():
        raise FileNotFoundError(f"file not found: {wav_path}")

    try:
        with wave.open(str(wav_path), "rb") as wav_file:
            channels = wav_file.getnchannels()
            sample_width = wav_file.getsampwidth()
            sample_rate = wav_file.getframerate()
            frames = wav_file.readframes(wav_file.getnframes())
    except wave.Error as exc:
        raise ValueError(f"could not read WAV file {wav_path}: {exc}") from exc

    if channels != 1:
        raise ValueError(f"expected mono WAV, got {channels} channels: {wav_path}")

    samples = pcm_bytes_to_float(frames, sample_width)
    return Audio(samples=samples, sample_rate=sample_rate)


def write_wav(path: str | Path, audio: Audio) -> None:
    wav_path = Path(path)
    pcm = float_to_pcm16(audio.samples)
    with wave.open(str(wav_path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(audio.sample_rate)
        wav_file.writeframes(pcm.tobytes())


def pcm_bytes_to_float(frames: bytes, sample_width: int) -> np.ndarray:
    if sample_width == 1:
        pcm = np.frombuffer(frames, dtype=np.uint8).astype(np.float64)
        return (pcm - 128.0) / 128.0
    if sample_width == 2:
        pcm = np.frombuffer(frames, dtype="<i2").astype(np.float64)
        return pcm / 32768.0
    if sample_width == 3:
        return pcm24_to_float(frames)
    if sample_width == 4:
        pcm = np.frombuffer(frames, dtype="<i4").astype(np.float64)
        return pcm / 2147483648.0
    raise ValueError(f"unsupported WAV sample width: {sample_width} bytes")


def float_to_pcm16(samples: np.ndarray) -> np.ndarray:
    clipped = np.clip(np.asarray(samples, dtype=np.float64), -1.0, 1.0)
    return np.rint(clipped * PCM_16_PEAK).astype("<i2")


def pcm24_to_float(frames: bytes) -> np.ndarray:
    packed = np.frombuffer(frames, dtype=np.uint8)
    if packed.size % 3 != 0:
        raise ValueError("24-bit WAV data is truncated")
    triples = packed.reshape(-1, 3).astype(np.int32)
    pcm = triples[:, 0] | (triples[:, 1] << 8) | (triples[:, 2] << 16)
    signed = np.where(pcm >= 1 << 23, pcm - (1 << 24), pcm)
    return signed.astype(np.float64) / 8388608.0
