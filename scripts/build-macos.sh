#!/bin/bash
# Build portable universal2 fortissimo and ff-plot folders for Intel and Apple Silicon Macs.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

BUILD_VENV="$ROOT/.venv-build"
WHEEL_ROOT="$ROOT/wheels"
X86_WHEELS="$WHEEL_ROOT/x86_64"
ARM_WHEELS="$WHEEL_ROOT/arm64"
FUSED_WHEELS="$WHEEL_ROOT/fused"
FORTISSIMO_SPEC="$ROOT/packaging/fortissimo.spec"
FF_PLOT_SPEC="$ROOT/packaging/ff-plot.spec"
FORTISSIMO_DIR="$ROOT/dist/fortissimo"
FF_PLOT_DIR="$ROOT/dist/ff-plot"
BINARY="$FORTISSIMO_DIR/fortissimo"
PLOT_BINARY="$FF_PLOT_DIR/ff-plot"

die() {
    echo "error: $*" >&2
    exit 1
}

is_universal2() {
    local python="$1"
    local info
    info="$(lipo -info "$python" 2>/dev/null || true)"
    [[ "$info" == *x86_64* && "$info" == *arm64* ]]
}

python_version_ok() {
    local python="$1"
    "$python" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'
}

find_universal2_python() {
    local candidate
    if [[ -n "${FORTISSIMO_PYTHON:-}" ]]; then
        candidate="$FORTISSIMO_PYTHON"
        [[ -x "$candidate" ]] || die "FORTISSIMO_PYTHON is not executable: $candidate"
        is_universal2 "$candidate" || die "FORTISSIMO_PYTHON is not a universal2 interpreter: $candidate"
        python_version_ok "$candidate" || die "FORTISSIMO_PYTHON must be Python 3.11 or newer"
        echo "$candidate"
        return
    fi

    local version
    for version in 3.14 3.13 3.12 3.11; do
        candidate="/Library/Frameworks/Python.framework/Versions/${version}/bin/python3"
        if [[ -x "$candidate" ]] && is_universal2 "$candidate" && python_version_ok "$candidate"; then
            echo "$candidate"
            return
        fi
    done

    cat >&2 <<'EOF'
error: a python.org universal2 Python 3.11+ is required to freeze fortissimo.

Homebrew Python is a single-architecture build and cannot produce a binary that
runs on both Intel and Apple Silicon.

Install the macOS 64-bit universal2 installer from:
  https://www.python.org/downloads/macos/

Then re-run:
  scripts/build-macos.sh
EOF
    exit 1
}

download_wheels() {
    local python="$1"
    local dest="$2"
    local platform="$3"
    local pyver
    pyver="$("$python" -c 'import sys; print(f"{sys.version_info.major}{sys.version_info.minor}")')"
    mkdir -p "$dest"
    "$python" -m pip download \
        --dest "$dest" \
        --platform "$platform" \
        --python-version "$pyver" \
        --implementation cp \
        --abi "cp${pyver}" \
        --abi abi3 \
        --abi none \
        --only-binary=:all: \
        "numpy>=2" \
        "matplotlib>=3.8"
}

fuse_wheels() {
    local python="$1"
    mkdir -p "$FUSED_WHEELS"
    "$python" - "$X86_WHEELS" "$ARM_WHEELS" "$FUSED_WHEELS" <<'PY'
import subprocess
import sys
from pathlib import Path

x86_dir, arm_dir, fused_dir = (Path(p) for p in sys.argv[1:])


def wheels(directory: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for path in directory.glob("*.whl"):
        name = path.name.split("-")[0].replace("_", "-").lower()
        found[name] = path
    return found


x86 = wheels(x86_dir)
arm = wheels(arm_dir)
missing = sorted(set(x86) ^ set(arm))
if missing:
    raise SystemExit(f"wheel sets differ between architectures: {', '.join(missing)}")

for name, x86_wheel in sorted(x86.items()):
    arm_wheel = arm[name]
    x86_name = x86_wheel.name
    arm_name = arm_wheel.name
    if "none-any" in x86_name and "none-any" in arm_name:
        target = fused_dir / x86_name
        target.write_bytes(x86_wheel.read_bytes())
        print(f"copy pure wheel: {x86_name}")
        continue
    if "universal2" in x86_name:
        target = fused_dir / x86_name
        target.write_bytes(x86_wheel.read_bytes())
        print(f"copy universal2 wheel: {x86_name}")
        continue
    if "universal2" in arm_name:
        target = fused_dir / arm_name
        target.write_bytes(arm_wheel.read_bytes())
        print(f"copy universal2 wheel: {arm_name}")
        continue
    print(f"fuse: {x86_name} + {arm_name}")
    subprocess.run(
        ["delocate-merge", str(x86_wheel), str(arm_wheel), "-w", str(fused_dir)],
        check=True,
    )
PY
}

sign_folder() {
    local folder="$1"
    local path
    while IFS= read -r -d '' path; do
        if file "$path" | grep -q "Mach-O"; then
            codesign --force --sign - "$path"
        fi
    done < <(find "$folder" -type f -print0)
}

elapsed_seconds() {
    local start="$1"
    local end="$2"
    "$ROOT/.venv-build/bin/python" -c "print(f'{$end - $start:.3f}')"
}

smoke_test() {
    local work
    work="$(mktemp -d "${TMPDIR:-/tmp}/fortissimo-smoke.XXXXXX")"
    trap 'rm -rf "$work"' RETURN

    "$BINARY" --help >/dev/null
    local version
    version="$("$BINARY" --version)"
    [[ "$version" == "fortissimo 0.0.0" ]] || die "unexpected --version output: $version"

    "$BINARY" --version >/dev/null
    local start end elapsed
    start="$(python -c 'import time; print(time.time())')"
    version="$("$BINARY" --version)"
    end="$(python -c 'import time; print(time.time())')"
    elapsed="$(elapsed_seconds "$start" "$end")"
    [[ "$version" == "fortissimo 0.0.0" ]] || die "unexpected --version output: $version"
    python -c "raise SystemExit(0 if float('$elapsed') < 3.0 else 1)" \
        || die "fortissimo --version took ${elapsed}s; expected under 3s for an onedir build"

    "$ROOT/.venv-build/bin/python" - "$work" <<'PY'
import sys
import wave
from pathlib import Path

import numpy as np

work = Path(sys.argv[1])
sample_rate = 44100
n_samples = 11025
time = np.arange(n_samples) / sample_rate
samples = np.clip(0.5 * np.sin(2.0 * np.pi * 440.0 * time), -1.0, 1.0)
pcm = (samples * 32767.0).astype("<i2")
path = work / "tone.wav"
with wave.open(str(path), "wb") as wav_file:
    wav_file.setnchannels(1)
    wav_file.setsampwidth(2)
    wav_file.setframerate(sample_rate)
    wav_file.writeframes(pcm.tobytes())
PY

    "$BINARY" info "$work/tone.wav" | grep -q "sample_rate: 44100"
    "$BINARY" notes "$work/tone.wav" -o "$work/tone.omi"
    grep -q "chord-seq" "$work/tone.omi"
    if "$BINARY" --help | grep -q "plot"; then
        die "fortissimo --help still lists plot"
    fi

    "$PLOT_BINARY" --help >/dev/null
    local plot_version
    plot_version="$("$PLOT_BINARY" --version)"
    [[ "$plot_version" == "ff-plot 0.0.0" ]] || die "unexpected ff-plot --version output: $plot_version"
    "$PLOT_BINARY" "$work/tone.wav" --waveform -o "$work/tone-waveform.png"
    [[ -s "$work/tone-waveform.png" ]] || die "ff-plot did not write a waveform PNG"
    echo "smoke test passed"
}

PYTHON="$(find_universal2_python)"
echo "using universal2 Python: $PYTHON"
lipo -info "$PYTHON"

rm -rf "$BUILD_VENV" "$WHEEL_ROOT"
"$PYTHON" -m venv "$BUILD_VENV"
# shellcheck disable=SC1091
source "$BUILD_VENV/bin/activate"
python -m pip install --upgrade pip
python -m pip install "delocate" "pyinstaller"

echo "downloading Intel wheels"
download_wheels "$PYTHON" "$X86_WHEELS" "macosx_14_0_x86_64"
echo "downloading Apple Silicon wheels"
download_wheels "$PYTHON" "$ARM_WHEELS" "macosx_14_0_arm64"
fuse_wheels "$PYTHON"

python -m pip install --no-index --find-links "$FUSED_WHEELS" "numpy>=2" "matplotlib>=3.8"
python -m pip install "$ROOT"

rm -rf "$ROOT/build" "$ROOT/dist"
pyinstaller --noconfirm --clean "$FORTISSIMO_SPEC"
pyinstaller --noconfirm --clean "$FF_PLOT_SPEC"

[[ -x "$BINARY" ]] || die "PyInstaller did not write $BINARY"
[[ -x "$PLOT_BINARY" ]] || die "PyInstaller did not write $PLOT_BINARY"
[[ -d "$FORTISSIMO_DIR/_internal" ]] || die "PyInstaller did not write $FORTISSIMO_DIR/_internal"
[[ -d "$FF_PLOT_DIR/_internal" ]] || die "PyInstaller did not write $FF_PLOT_DIR/_internal"
sign_folder "$FORTISSIMO_DIR"
sign_folder "$FF_PLOT_DIR"

echo "architectures:"
lipo -info "$BINARY"
lipo -info "$PLOT_BINARY"
info="$(lipo -info "$BINARY")"
plot_info="$(lipo -info "$PLOT_BINARY")"
[[ "$info" == *x86_64* && "$info" == *arm64* ]] || die "dist/fortissimo/fortissimo is not universal2"
[[ "$plot_info" == *x86_64* && "$plot_info" == *arm64* ]] || die "dist/ff-plot/ff-plot is not universal2"

smoke_test
echo "wrote: $FORTISSIMO_DIR"
echo "wrote: $FF_PLOT_DIR"
