#!/bin/bash
# Copy the built fortissimo kernel folder into the om-ff library in this repo.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FOLDER="$ROOT/dist/fortissimo"
BINARY="$FOLDER/fortissimo"
LIB_SRC="$ROOT/om-ff"
DEST="$LIB_SRC/resources/bin/mac/fortissimo"

die() {
    echo "error: $*" >&2
    exit 1
}

[[ -x "$BINARY" ]] || die "missing executable $BINARY; run scripts/build-macos.sh first"
[[ -d "$FOLDER/_internal" ]] || die "missing onedir folder $FOLDER/_internal; run scripts/build-macos.sh first"
[[ -f "$LIB_SRC/om-ff.lisp" ]] || die "missing library loader $LIB_SRC/om-ff.lisp"

mkdir -p "$LIB_SRC/resources/bin/mac"
rm -rf "$DEST"
cp -R "$FOLDER" "$DEST"
chmod +x "$DEST/fortissimo"

echo "bundled fortissimo in $DEST/fortissimo"
