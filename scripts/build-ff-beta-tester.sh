#!/bin/bash
# Build FFBetaTester.app and bundle a relocatable CPython runtime.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PACKAGE="$ROOT/macos/FFBetaTester"
CACHE="$PACKAGE/.python-runtime"
APP="$ROOT/dist/FFBetaTester.app"
PYTHON_RELEASE="20261215"
PYTHON_VERSION="3.13.18"

die() {
    echo "error: $*" >&2
    exit 1
}

download_python() {
    local arch="$1"
    local dest="$CACHE/python-$arch"
    local triple
    case "$arch" in
        arm64) triple="aarch64-apple-darwin" ;;
        x86_64) triple="x86_64-apple-darwin" ;;
        *) die "unsupported architecture $arch" ;;
    esac
    if [[ -x "$dest/bin/python3" ]]; then
        return
    fi
    local archive="cpython-${PYTHON_VERSION}+${PYTHON_RELEASE}-${triple}-install_only.tar.gz"
    local url="https://github.com/astral-sh/python-build-standalone/releases/download/${PYTHON_RELEASE}/${archive}"
    local work
    work="$(mktemp -d "${TMPDIR:-/tmp}/ff-beta-python.XXXXXX")"
    echo "downloading $archive"
    curl -fsSL "$url" -o "$work/$archive"
    tar -xzf "$work/$archive" -C "$work"
    rm -rf "$dest"
    mkdir -p "$CACHE"
    mv "$work/python" "$dest"
    rm -rf "$work"
    [[ -x "$dest/bin/python3" ]] || die "python runtime for $arch is missing python3"
}

command -v swift >/dev/null || die "swift is required to build FFBetaTester"
mkdir -p "$CACHE"
download_python arm64
download_python x86_64

echo "checking FFBetaTester"
swift run --package-path "$PACKAGE" FFBetaTesterCheck

echo "building FFBetaTester"
swift build --package-path "$PACKAGE" -c release --product FFBetaTester

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$PACKAGE/.build/release/FFBetaTester" "$APP/Contents/MacOS/FFBetaTester"
cp "$PACKAGE/Info.plist" "$APP/Contents/Info.plist"
cp "$PACKAGE/FFBetaTester.icns" "$APP/Contents/Resources/FFBetaTester.icns"
cp -R "$CACHE/python-arm64" "$APP/Contents/Resources/python-arm64"
cp -R "$CACHE/python-x86_64" "$APP/Contents/Resources/python-x86_64"
chmod +x "$APP/Contents/MacOS/FFBetaTester"

echo "built $APP"
