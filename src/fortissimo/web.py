"""HTTP server for the experimental notes web interface."""

from __future__ import annotations

import io
import json
import math
import struct
import threading
import wave
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import numpy as np

from fortissimo.audio import Audio, float_to_pcm16
from fortissimo.notes import Note, chord_seq_omi, notes_to_chord_seq, thin_notes
from fortissimo.pipeline import NotesParams, NotesPipeline, validate_params
from fortissimo.stft import Stft

STATIC_DIR = Path(__file__).with_name("web_static")
DISPLAY_MAX_HZ = 5000.0
SPECTROGRAM_WIDTH = 1200
SPECTROGRAM_HEIGHT = 640
WAVEFORM_POINTS = 1200
GUI_MAX_PARTIALS = 20
GUI_AMP_THRESHOLD_DB = -20.0
PITCH_CLASSES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
}


class NotesSession:
    def __init__(self, audio: Audio, source: str | Path) -> None:
        self.audio = audio
        self.source = Path(source)
        self.pipeline = NotesPipeline(
            audio,
            NotesParams(max_partials=GUI_MAX_PARTIALS, amp_threshold_db=GUI_AMP_THRESHOLD_DB),
        )
        self.pipeline.update()
        self.lock = threading.Lock()

    def snapshot(self) -> dict[str, object]:
        with self.lock:
            return session_payload(self)

    def spectrogram_png(self) -> bytes:
        with self.lock:
            if self.pipeline.stft is None:
                raise RuntimeError("analysis is not ready")
            max_hz = min(DISPLAY_MAX_HZ, self.audio.sample_rate / 2.0)
            return grayscale_png(spectrogram_pixels(self.pipeline.stft, max_hz))

    def audio_wav(self) -> bytes:
        return wav_bytes(self.audio)

    def analyze(self, payload: dict[str, object]) -> dict[str, object]:
        params = params_from_payload(payload, self.pipeline.params)
        with self.lock:
            self.pipeline.update(params)
            return session_payload(self)

    def export_omi(self, payload: dict[str, object]) -> tuple[str, bytes]:
        amp_threshold_db = float(payload.get("amp_threshold_db", GUI_AMP_THRESHOLD_DB))
        density_value = float(payload.get("density", 0.0))
        if density_value < 0.0:
            raise ValueError("density must be non-negative")
        density = None if density_value == 0.0 else density_value
        with self.lock:
            if self.pipeline.candidate_notes is None:
                raise RuntimeError("analysis is not ready")
            notes = thin_notes(
                self.pipeline.candidate_notes,
                self.audio.duration,
                amp_threshold_db=amp_threshold_db,
                density=density,
            )
            body = chord_seq_omi(notes_to_chord_seq(notes)).encode("utf-8")
            filename = f"{self.source.stem}.omi"
        return filename, body


def serve_notes(
    audio: Audio,
    source: str | Path,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> ThreadingHTTPServer:
    session = NotesSession(audio, source)
    server = ThreadingHTTPServer((host, port), make_handler(session))
    return server


def make_handler(session: NotesSession) -> type[BaseHTTPRequestHandler]:
    class NotesHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == "/api/session":
                self._send_json(session.snapshot())
                return
            if path == "/api/spectrogram.png":
                self._send_bytes(session.spectrogram_png(), "image/png")
                return
            if path == "/api/audio.wav":
                self._send_bytes(session.audio_wav(), "audio/wav")
                return
            self._send_static(path)

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            try:
                payload = self._read_json()
                if path == "/api/analyze":
                    self._send_json(session.analyze(payload))
                    return
                if path == "/api/export":
                    filename, body = session.export_omi(payload)
                    self._send_bytes(
                        body,
                        "application/octet-stream",
                        extra_headers={
                            "Content-Disposition": f'attachment; filename="{filename}"',
                        },
                    )
                    return
                self.send_error(404, "not found")
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_json({"error": str(exc)}, status=400)

        def log_message(self, format: str, *args: object) -> None:
            return

        def _read_json(self) -> dict[str, object]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length else b"{}"
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("expected a JSON object")
            return payload

        def _send_json(self, payload: dict[str, object], status: int = 200) -> None:
            self._send_bytes(json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8", status)

        def _send_bytes(
            self,
            body: bytes,
            content_type: str,
            status: int = 200,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if extra_headers:
                for name, value in extra_headers.items():
                    self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def _send_static(self, path: str) -> None:
            relative = "index.html" if path in {"", "/"} else path.lstrip("/")
            target = (STATIC_DIR / relative).resolve()
            if STATIC_DIR.resolve() not in target.parents and target != STATIC_DIR.resolve():
                self.send_error(403, "forbidden")
                return
            if not target.is_file():
                self.send_error(404, "not found")
                return
            body = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", CONTENT_TYPES.get(target.suffix, "application/octet-stream"))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return NotesHandler


def session_payload(session: NotesSession) -> dict[str, object]:
    pipeline = session.pipeline
    if pipeline.stft is None or pipeline.tracks is None or pipeline.candidate_notes is None:
        raise RuntimeError("analysis is not ready")
    max_hz = min(DISPLAY_MAX_HZ, session.audio.sample_rate / 2.0)
    return {
        "source": session.source.name,
        "duration": session.audio.duration,
        "sample_rate": session.audio.sample_rate,
        "max_hz": max_hz,
        "params": params_payload(pipeline.params),
        "waveform": waveform_payload(session.audio),
        "spectrogram": {
            "width": SPECTROGRAM_WIDTH,
            "height": SPECTROGRAM_HEIGHT,
            "url": "/api/spectrogram.png",
        },
        "audio": {"url": "/api/audio.wav"},
        "tracks": tracks_payload(pipeline.tracks),
        "candidates": candidates_payload(pipeline.candidate_notes),
    }


def params_payload(params: NotesParams) -> dict[str, object]:
    return {
        "fa": params.fa,
        "death_db": params.death_db,
        "max_partials": params.max_partials,
        "min_length": params.min_length,
        "amp_threshold_db": params.amp_threshold_db,
        "density": params.density,
    }


def params_from_payload(payload: dict[str, object], current: NotesParams) -> NotesParams:
    params = NotesParams(
        fa=float(payload.get("fa", current.fa)),
        death_db=float(payload.get("death_db", current.death_db)),
        max_partials=int(payload.get("max_partials", current.max_partials)),
        min_length=float(payload.get("min_length", current.min_length)),
        amp_threshold_db=current.amp_threshold_db,
        density=current.density,
    )
    validate_params(params)
    return params


def waveform_payload(audio: Audio) -> dict[str, object]:
    samples = np.asarray(audio.samples, dtype=np.float64)
    if samples.size == 0:
        return {"min": [], "max": []}
    points = min(WAVEFORM_POINTS, int(samples.size))
    edges = np.linspace(0, samples.size, points + 1, dtype=int)
    mins: list[float] = []
    maxs: list[float] = []
    for start, end in zip(edges[:-1], edges[1:]):
        chunk = samples[start:max(end, start + 1)]
        mins.append(float(np.min(chunk)))
        maxs.append(float(np.max(chunk)))
    return {"min": mins, "max": maxs}


def spectrogram_pixels(stft: Stft, max_hz: float) -> np.ndarray:
    if stft.n_frames == 0 or stft.n_bins == 0:
        return np.zeros((SPECTROGRAM_HEIGHT, SPECTROGRAM_WIDTH), dtype=np.uint8)
    nyquist = stft.sample_rate / 2.0
    max_bin = max(1, int(round(max_hz / nyquist * (stft.n_bins - 1))))
    cropped = np.maximum(stft.magnitude[:, : max_bin + 1], 1e-12)
    db = 20.0 * np.log10(cropped)
    peak = float(np.max(db))
    scaled = np.clip((db - (peak - 80.0)) / 80.0, 0.0, 1.0)
    image = resize_grid(scaled, SPECTROGRAM_HEIGHT, SPECTROGRAM_WIDTH)
    # Low frequencies at the bottom of the image.
    return np.flipud(np.round(image * 140.0).astype(np.uint8))


def resize_grid(values: np.ndarray, height: int, width: int) -> np.ndarray:
    row_index = np.linspace(0, values.shape[1] - 1, height)
    col_index = np.linspace(0, values.shape[0] - 1, width)
    rows = np.clip(np.round(row_index).astype(int), 0, values.shape[1] - 1)
    cols = np.clip(np.round(col_index).astype(int), 0, values.shape[0] - 1)
    return values[cols][:, rows].T


def tracks_payload(tracks: list) -> list[dict[str, object]]:
    payload = []
    for track in tracks:
        payload.append(
            {
                "id": track.track_id,
                "points": [[point.time, point.frequency] for point in track.points],
            }
        )
    return payload


def candidates_payload(notes: list[Note]) -> list[dict[str, object]]:
    peak = max((note.amplitude for note in notes), default=0.0)
    payload = []
    for note in notes:
        amp_db = -999.0
        if peak > 0.0 and note.amplitude > 0.0:
            amp_db = 20.0 * math.log10(note.amplitude / peak)
        payload.append(
            {
                "onset": note.onset,
                "duration": note.duration,
                "frequency": note.frequency,
                "amplitude": note.amplitude,
                "amp_db": amp_db,
                "midic": note.midic,
                "pitch_class": pitch_class_name(note.midic),
            }
        )
    return payload


def pitch_class_name(midic: int) -> str:
    midi = int(round(midic / 100.0))
    return PITCH_CLASSES[midi % 12]


def wav_bytes(audio: Audio) -> bytes:
    buffer = io.BytesIO()
    pcm = float_to_pcm16(audio.samples)
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(audio.sample_rate)
        wav_file.writeframes(pcm.tobytes())
    return buffer.getvalue()


def grayscale_png(pixels: np.ndarray) -> bytes:
    height, width = pixels.shape
    raw = b"".join(b"\x00" + pixels[row].tobytes() for row in range(height))
    return b"".join(
        [
            b"\x89PNG\r\n\x1a\n",
            png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)),
            png_chunk(b"IDAT", zlib.compress(raw, 9)),
            png_chunk(b"IEND", b""),
        ]
    )


def png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
