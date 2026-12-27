"""ff client: send commands to the dev server, or run the built executable."""

from __future__ import annotations

import argparse
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path

from fortissimo.devserver import (
    DEFAULT_HOST,
    DEFAULT_PORT,
    DEFAULT_URL,
    PROBE_TIMEOUT_SECONDS,
    dump_sexp,
    load_sexp,
    serve,
)

MISSING_EXECUTABLE = (
    "fortissimo dev server is not running and the built executable was not found.\n"
    "Start it with: ff serve\n"
    "Or build it with: scripts/build-macos.sh\n"
)


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["serve"]:
        return serve_command(args[1:])
    url = os.environ.get("FORTISSIMO_DEV_URL", DEFAULT_URL)
    if server_is_up(url):
        return forward(url, args)
    binary = find_built_executable()
    if binary is None:
        sys.stderr.write(MISSING_EXECUTABLE)
        return 1
    resolved = str(binary.resolve())
    try:
        os.execv(resolved, [resolved, *args])
    except OSError as exc:
        print(f"could not run {resolved}: {exc.strerror}", file=sys.stderr)
        return 1


def serve_command(args: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="ff serve",
        description="Run the fortissimo development server.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"port (default: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_HOST,
        help="bind address (only 127.0.0.1 is accepted)",
    )
    try:
        parsed = parser.parse_args(list(args))
    except SystemExit as exc:
        code = exc.code
        return 0 if code is None else int(code)
    if parsed.host != DEFAULT_HOST:
        print("ff serve listens on 127.0.0.1 only", file=sys.stderr)
        return 1
    try:
        serve(parsed.port)
    except OSError as exc:
        print(
            "fortissimo dev server is already running at "
            f"http://{DEFAULT_HOST}:{parsed.port} ({exc.strerror})",
            file=sys.stderr,
        )
        return 1
    return 0


def server_is_up(url: str) -> bool:
    try:
        with urllib.request.urlopen(health_url(url), timeout=PROBE_TIMEOUT_SECONDS) as response:
            return response.status == 200 and response.read().strip() == b"ok"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False


def forward(url: str, argv: Sequence[str]) -> int:
    """POST argv to a server that already answered /health."""
    body = dump_sexp({"cwd": os.getcwd(), "argv": list(argv)}).encode("utf-8")
    request = urllib.request.Request(
        run_url(url),
        data=body,
        method="POST",
        headers={"Content-Type": "text/plain; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(request) as response:
            payload = response.read()
    except urllib.error.HTTPError as exc:
        return report_result(exc.read(), fallback_code=1)
    except urllib.error.URLError as exc:
        print(f"fortissimo dev server request failed: {exc.reason}", file=sys.stderr)
        return 1
    return report_result(payload, fallback_code=1)


def find_built_executable() -> Path | None:
    """Return FORTISSIMO_BIN when it is a file, otherwise the repo's frozen kernel."""
    env = os.environ.get("FORTISSIMO_BIN")
    if env:
        candidate = Path(env)
        if candidate.is_file():
            return candidate
    bundled = Path(__file__).resolve().parents[2] / "dist" / "fortissimo" / "fortissimo"
    if bundled.is_file():
        return bundled
    return None


def report_result(payload: bytes, fallback_code: int) -> int:
    try:
        result = load_sexp(payload.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        sys.stderr.write(payload.decode("utf-8", errors="replace"))
        return fallback_code
    if not isinstance(result, dict):
        print("fortissimo dev server returned an unexpected response", file=sys.stderr)
        return fallback_code
    stdout = result.get("stdout", "")
    stderr = result.get("stderr", "")
    code = result.get("code", fallback_code)
    if not isinstance(stdout, str) or not isinstance(stderr, str) or not isinstance(code, int):
        print("fortissimo dev server returned an unexpected response", file=sys.stderr)
        return fallback_code
    sys.stdout.write(stdout)
    sys.stderr.write(stderr)
    return code


def run_url(url: str) -> str:
    return url.rstrip("/") + "/run"


def health_url(url: str) -> str:
    return url.rstrip("/") + "/health"
