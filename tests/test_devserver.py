import io
import os
import subprocess
import sys
import threading
import time
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np

from fortissimo.audio import Audio, write_wav
from fortissimo.cli import main as cli_main
from fortissimo.devclient import (
    find_built_executable,
    main,
    server_is_up,
)
from fortissimo.devserver import dump_sexp, load_sexp, open_server, run_command


def test_sexp_round_trip() -> None:
    samples: list[object] = [
        {"cwd": "/tmp", "argv": ["--version"]},
        {"code": 0, "stdout": "fortissimo 0.1.0\n", "stderr": ""},
        {
            "cwd": "/tmp",
            "argv": ['say "hi"', "a\\b", "line1\nline2", "café", "tab\there", ""],
        },
        {"code": 1, "stdout": "", "stderr": "error: file not found\n"},
    ]
    for sample in samples:
        assert load_sexp(dump_sexp(sample)) == sample


def test_sexp_reads_uppercase_keywords() -> None:
    text = '(:CWD "/tmp" :ARGV ("--version"))'
    assert load_sexp(text) == {"cwd": "/tmp", "argv": ["--version"]}


def test_sexp_treats_escaped_newline_as_line_continuation() -> None:
    assert load_sexp('"a\\\nb"') == "ab"


def test_version_through_server() -> None:
    server = RunningServer()
    try:
        with urllib.request.urlopen(server.url + "/health", timeout=1) as response:
            assert response.read() == b"ok"
        payload = post_run(server.url, os.getcwd(), ["--version"])
    finally:
        server.stop()
    assert payload["code"] == 0
    assert payload["stdout"].strip() == "fortissimo 0.1.0"
    assert payload["stderr"] == ""


def test_info_matches_cli_and_uses_cwd(tmp_path: Path) -> None:
    wav_dir = tmp_path / "sounds"
    wav_dir.mkdir()
    wav_path = wav_dir / "tone.wav"
    write_wav(wav_path, tone())
    expected = io_stdout(["info", str(wav_path)])

    server = RunningServer()
    try:
        payload = post_run(server.url, str(wav_dir), ["info", "tone.wav"])
    finally:
        server.stop()

    assert payload["code"] == 0
    assert payload["stdout"] == expected
    assert "sample_rate: 44100" in payload["stdout"]
    assert payload["stderr"] == ""


def test_client_forwards_when_server_is_up(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    marker = tmp_path / "ran"
    binary = tmp_path / "fortissimo"
    binary.write_text(f"#!/bin/sh\necho ran > {marker}\nexit 9\n")
    binary.chmod(0o755)
    server = RunningServer()
    try:
        monkeypatch.setenv("FORTISSIMO_DEV_URL", server.url)
        monkeypatch.setenv("FORTISSIMO_BIN", str(binary))
        code = main(["--version"])
    finally:
        server.stop()
    captured = capsys.readouterr()
    assert code == 0
    assert captured.out.strip() == "fortissimo 0.1.0"
    assert not marker.exists()


def test_client_does_not_fall_back_after_probe(monkeypatch) -> None:
    monkeypatch.setattr("fortissimo.devclient.server_is_up", lambda url: True)
    monkeypatch.setattr("fortissimo.devclient.forward", lambda url, args: 7)

    def fail_if_called() -> Path:
        raise AssertionError("fallback executable was used")

    monkeypatch.setattr("fortissimo.devclient.find_built_executable", fail_if_called)
    assert main(["info", "x.wav"]) == 7


def test_client_execs_built_executable_when_server_is_down(tmp_path: Path) -> None:
    binary = tmp_path / "fortissimo"
    binary.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
    binary.chmod(0o755)
    env = os.environ.copy()
    env["FORTISSIMO_BIN"] = str(binary)
    env["FORTISSIMO_DEV_URL"] = "http://127.0.0.1:1"
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from fortissimo.devclient import main; main(['info', 'tone.wav'])",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0
    assert result.stdout == "info\ntone.wav\n"


def test_missing_server_and_binary(monkeypatch, capsys) -> None:
    monkeypatch.setattr("fortissimo.devclient.server_is_up", lambda url: False)
    monkeypatch.setattr("fortissimo.devclient.find_built_executable", lambda: None)
    code = main(["info", "x.wav"])
    assert code == 1
    error = capsys.readouterr().err
    assert "ff serve" in error
    assert "scripts/build-macos.sh" in error


def test_serve_is_local(monkeypatch) -> None:
    seen: dict[str, int] = {}

    def fake_serve(port: int) -> None:
        seen["port"] = port

    monkeypatch.setattr("fortissimo.devclient.serve", fake_serve)
    assert main(["serve", "--port", "9876"]) == 0
    assert seen["port"] == 9876


def test_serve_refuses_other_hosts(capsys) -> None:
    assert main(["serve", "--host", "0.0.0.0"]) == 1
    assert "127.0.0.1" in capsys.readouterr().err


def test_probe_fails_when_nothing_is_listening() -> None:
    assert server_is_up("http://127.0.0.1:1") is False


def test_find_built_executable_prefers_env(tmp_path: Path, monkeypatch) -> None:
    binary = tmp_path / "custom"
    binary.write_text("#!/bin/sh\n")
    binary.chmod(0o755)
    monkeypatch.setenv("FORTISSIMO_BIN", str(binary))
    assert find_built_executable() == binary


def test_run_command_invokes_module(monkeypatch, tmp_path: Path) -> None:
    captured: dict[str, object] = {}

    def fake_run(argv, **kwargs):
        captured["argv"] = argv
        captured["cwd"] = kwargs["cwd"]
        return subprocess.CompletedProcess(argv, 0, stdout="ok\n", stderr="")

    monkeypatch.setattr("fortissimo.devserver.subprocess.run", fake_run)
    code, stdout, stderr = run_command(str(tmp_path), ["info", "a.wav"])
    assert code == 0
    assert stdout == "ok\n"
    assert stderr == ""
    assert captured["argv"] == [sys.executable, "-m", "fortissimo", "info", "a.wav"]
    assert captured["cwd"] == str(tmp_path)


def test_ff_help_uses_dev_server(monkeypatch, capsys) -> None:
    server = RunningServer()
    try:
        monkeypatch.setenv("FORTISSIMO_DEV_URL", server.url)
        code = main(["--help"])
    finally:
        server.stop()
    captured = capsys.readouterr()
    assert code == 0
    assert "info" in captured.out
    assert "Offline FFT analysis and resynthesis." in captured.out


class RunningServer:
    def __init__(self) -> None:
        self.server = open_server(0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address[:2]
        self.url = f"http://{host}:{port}"
        deadline = time.time() + 2
        while time.time() < deadline:
            if server_is_up(self.url):
                return
            time.sleep(0.02)
        raise AssertionError(f"server did not start: {self.url}")

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


def post_run(url: str, cwd: str, argv: list[str]) -> dict[str, object]:
    body = dump_sexp({"cwd": cwd, "argv": argv}).encode("utf-8")
    request = urllib.request.Request(url + "/run", data=body, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        result = load_sexp(response.read().decode("utf-8"))
    assert isinstance(result, dict)
    return result


def io_stdout(argv: list[str]) -> str:
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        assert cli_main(argv) == 0
    return buffer.getvalue()


def tone() -> Audio:
    sample_rate = 44100
    count = 11025
    time_axis = np.arange(count) / sample_rate
    samples = 0.5 * np.sin(2.0 * np.pi * 440.0 * time_axis)
    return Audio(samples=samples, sample_rate=sample_rate)
