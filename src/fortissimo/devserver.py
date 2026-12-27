"""Development server that runs fortissimo commands from the editable install."""

from __future__ import annotations

import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8766
DEFAULT_URL = f"http://{DEFAULT_HOST}:{DEFAULT_PORT}"
HEALTH_PATH = "/health"
RUN_PATH = "/run"
PROBE_TIMEOUT_SECONDS = 0.2


def serve(port: int = DEFAULT_PORT) -> None:
    """Listen on 127.0.0.1 until interrupted."""
    server = open_server(port)
    host, bound_port = server.server_address[:2]
    print(f"fortissimo dev server at http://{host}:{bound_port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return
    finally:
        server.server_close()


def open_server(port: int = 0) -> ThreadingHTTPServer:
    """Bind a server. Port 0 asks the OS for a free port."""
    return ThreadingHTTPServer((DEFAULT_HOST, port), DevHandler)


def dump_sexp(value: object) -> str:
    """Write a value using the Lisp prin1 subset this server accepts."""
    parts: list[str] = []
    _write_sexp(value, parts)
    return "".join(parts)


def load_sexp(text: str) -> object:
    """Read one s-expression written by dump_sexp or by Lisp prin1."""
    parser = _Parser(text)
    value = _decode(parser.parse())
    parser.finish()
    return value


class DevHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if urlparse(self.path).path != HEALTH_PATH:
            self._send(404, b"not found\n")
            return
        self._send(200, b"ok")

    def do_POST(self) -> None:
        if urlparse(self.path).path != RUN_PATH:
            self._send(404, b"not found\n")
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            cwd, argv = command_from_request(load_sexp(raw.decode("utf-8")))
        except (UnicodeDecodeError, ValueError) as exc:
            body = dump_sexp({"code": 2, "stdout": "", "stderr": f"{exc}\n"}).encode("utf-8")
            self._send(400, body)
            return
        print(" ".join(argv), file=sys.stderr, flush=True)
        code, stdout, stderr = run_command(cwd, argv)
        body = dump_sexp({"code": code, "stdout": stdout, "stderr": stderr}).encode("utf-8")
        self._send(200, body)

    def log_message(self, format: str, *args: object) -> None:
        return

    def _send(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run_command(cwd: str, argv: list[str]) -> tuple[int, str, str]:
    """Run argv in a fresh interpreter so source edits apply on the next call."""
    if not os.path.isdir(cwd):
        return 1, "", f"directory not found: {cwd}\n"
    try:
        completed = subprocess.run(
            [sys.executable, "-m", "fortissimo", *argv],
            cwd=cwd,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        return 1, "", f"{exc}\n"
    return completed.returncode, completed.stdout, completed.stderr


def command_from_request(payload: object) -> tuple[str, list[str]]:
    if not isinstance(payload, dict):
        raise ValueError("request must be a property list")
    cwd = payload.get("cwd")
    argv = payload.get("argv")
    if not isinstance(cwd, str) or not cwd:
        raise ValueError("request must contain :cwd")
    if not isinstance(argv, list) or not all(isinstance(item, str) for item in argv):
        raise ValueError("request must contain :argv")
    return cwd, argv


class _Keyword:
    def __init__(self, name: str) -> None:
        self.name = name


def _decode(value: object) -> object:
    if isinstance(value, _Keyword):
        raise ValueError("bare keyword in s-expression")
    if isinstance(value, list):
        return _decode_list(value)
    return value


def _decode_list(items: list[object]) -> object:
    if (
        items
        and len(items) % 2 == 0
        and all(isinstance(items[index], _Keyword) for index in range(0, len(items), 2))
    ):
        decoded: dict[str, object] = {}
        for index in range(0, len(items), 2):
            key = items[index]
            assert isinstance(key, _Keyword)
            decoded[key.name] = _decode(items[index + 1])
        return decoded
    return [_decode(item) for item in items]


def _write_sexp(value: object, parts: list[str]) -> None:
    if isinstance(value, dict):
        parts.append("(")
        for index, (key, item) in enumerate(value.items()):
            if index:
                parts.append(" ")
            parts.append(":")
            parts.append(str(key))
            parts.append(" ")
            _write_sexp(item, parts)
        parts.append(")")
        return
    if isinstance(value, list):
        parts.append("(")
        for index, item in enumerate(value):
            if index:
                parts.append(" ")
            _write_sexp(item, parts)
        parts.append(")")
        return
    if isinstance(value, str):
        parts.append('"')
        for char in value:
            if char in {'\\', '"'}:
                parts.append("\\")
            parts.append(char)
        parts.append('"')
        return
    if isinstance(value, int) and not isinstance(value, bool):
        parts.append(str(value))
        return
    raise TypeError(f"cannot write {type(value).__name__} as an s-expression")


class _Parser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.index = 0

    def parse(self) -> object:
        self._skip()
        if self._eof():
            raise ValueError("empty s-expression")
        char = self.text[self.index]
        if char == "(":
            return self._list()
        if char == '"':
            return self._string()
        if char == ":":
            return self._keyword()
        if char == "-" or char.isdigit():
            return self._integer()
        raise ValueError(f"unexpected character {char!r} in s-expression")

    def finish(self) -> None:
        self._skip()
        if not self._eof():
            raise ValueError("trailing data in s-expression")

    def _list(self) -> list[object]:
        self.index += 1
        items: list[object] = []
        while True:
            self._skip()
            if self._eof():
                raise ValueError("unterminated list")
            if self.text[self.index] == ")":
                self.index += 1
                return items
            items.append(self.parse())

    def _string(self) -> str:
        self.index += 1
        chars: list[str] = []
        while not self._eof():
            char = self.text[self.index]
            self.index += 1
            if char == '"':
                return "".join(chars)
            if char == "\\":
                if self._eof():
                    raise ValueError("unterminated escape in string")
                escaped = self.text[self.index]
                self.index += 1
                if escaped != "\n":
                    chars.append(escaped)
                continue
            chars.append(char)
        raise ValueError("unterminated string")

    def _keyword(self) -> _Keyword:
        self.index += 1
        start = self.index
        while not self._eof() and _token_char(self.text[self.index]):
            self.index += 1
        if start == self.index:
            raise ValueError("missing keyword name")
        return _Keyword(self.text[start : self.index].lower())

    def _integer(self) -> int:
        start = self.index
        if self.text[self.index] == "-":
            self.index += 1
            if self._eof() or not self.text[self.index].isdigit():
                raise ValueError("invalid integer")
        while not self._eof() and self.text[self.index].isdigit():
            self.index += 1
        return int(self.text[start : self.index])

    def _skip(self) -> None:
        while not self._eof() and self.text[self.index].isspace():
            self.index += 1

    def _eof(self) -> bool:
        return self.index >= len(self.text)


def _token_char(char: str) -> bool:
    return char.isalnum() or char in "-_"
