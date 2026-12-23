"""Command-line interface for the experimental notes web interface."""

import argparse
import sys
import webbrowser
from collections.abc import Sequence

from fortissimo import __version__
from fortissimo.audio import read_wav
from fortissimo.web import serve_notes


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        audio = read_wav(args.path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    server = serve_notes(audio, args.path, host=args.host, port=args.port)
    host, port = server.server_address[:2]
    url = f"http://{host}:{port}/"
    print(f"ff-gui: {url}", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ff-gui",
        description="Open an experimental notes analysis page for a mono WAV file.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"ff-gui {__version__}",
    )
    parser.add_argument("path", help="path to a mono WAV file")
    parser.add_argument("--host", default="127.0.0.1", help="bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="port (default: 8765)")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="serve the page without opening a browser",
    )
    return parser


if __name__ == "__main__":
    sys.exit(main())
