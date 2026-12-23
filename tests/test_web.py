import json
import threading
from http.client import HTTPConnection
from pathlib import Path

import numpy as np

from fortissimo.audio import Audio, write_wav
from fortissimo.web import serve_notes


def test_session_serves_page_and_candidate_notes(tmp_path: Path) -> None:
    wav_path = tmp_path / "three.wav"
    write_wav(wav_path, three_sine_audio())
    server = serve_notes(three_sine_audio(), wav_path, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address[:2]
        page = request(host, port, "GET", "/")
        session = json.loads(request(host, port, "GET", "/api/session"))
        spectrogram = request_bytes(host, port, "GET", "/api/spectrogram.png")
        audio = request_bytes(host, port, "GET", "/api/audio.wav")
    finally:
        server.shutdown()
        server.server_close()

    assert "ff-gui" in page
    assert session["candidates"]
    assert session["tracks"]
    assert session["params"]["max_partials"] == 20
    assert session["params"]["amp_threshold_db"] == -20
    assert session["spectrogram"]["width"] > 0
    assert spectrogram.startswith(b"\x89PNG\r\n\x1a\n")
    assert session["audio"]["url"] == "/api/audio.wav"
    assert audio.startswith(b"RIFF")
    assert session["waveform"]["min"]


def test_analyze_retracks_without_requiring_amp_threshold(tmp_path: Path) -> None:
    wav_path = tmp_path / "tone.wav"
    audio = sine_audio()
    write_wav(wav_path, audio)
    server = serve_notes(audio, wav_path, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address[:2]
        first = json.loads(request(host, port, "GET", "/api/session"))
        second = json.loads(
            request(
                host,
                port,
                "POST",
                "/api/analyze",
                {"fa": 80, "death_db": -60, "max_partials": 40, "min_length": 0.009},
            )
        )
    finally:
        server.shutdown()
        server.server_close()

    assert first["params"]["fa"] == 40
    assert second["params"]["fa"] == 80
    assert second["candidates"]


def test_export_writes_chord_seq_omi(tmp_path: Path) -> None:
    wav_path = tmp_path / "tone.wav"
    audio = sine_audio()
    write_wav(wav_path, audio)
    server = serve_notes(audio, wav_path, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address[:2]
        body = request(
            host,
            port,
            "POST",
            "/api/export",
            {"amp_threshold_db": -20, "density": 0},
        )
    finally:
        server.shutdown()
        server.server_close()

    assert "chord-seq" in body
    assert ":lmidic" in body


def request(host: str, port: int, method: str, path: str, payload: dict | None = None) -> str:
    return request_bytes(host, port, method, path, payload).decode("utf-8")


def request_bytes(
    host: str,
    port: int,
    method: str,
    path: str,
    payload: dict | None = None,
) -> bytes:
    connection = HTTPConnection(host, port, timeout=10)
    body = None if payload is None else json.dumps(payload)
    headers = {} if body is None else {"Content-Type": "application/json"}
    connection.request(method, path, body=body, headers=headers)
    response = connection.getresponse()
    data = response.read()
    connection.close()
    assert response.status == 200
    return data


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
