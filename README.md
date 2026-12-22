# fortissimo

Offline FFT analysis and resynthesis.

## Setup

Create a virtual environment, install the package, and install pytest for the test suite:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

`pip install -e ".[dev]"` installs fortissimo in editable mode and installs pytest, which is listed as a development dependency. To install pytest on its own:

```bash
pip install pytest
```

## CLI

```bash
fortissimo --help
fortissimo --version
fortissimo info sound.wav
fo info sound.wav
fo analyze sound.wav -o analysis.npz
fo resynth analysis.npz -o out.wav
fo plot sound.wav
fo plot analysis.npz --spectrogram -o spec.png
fo stretch sound.wav --factor 2 -o stretch.wav
fo shift sound.wav --ratio 1.5 -o shift.wav
fo stretch sound.wav --breakpoints stretch.txt -o stretch.wav
fo gain sound.wav --factor 0.5 -o gain.wav
fo filter sound.wav --breakpoints lowpass.txt -o filter.wav
fo peaks sound.wav -o peaks.txt
fo track sound.wav -o tracks.txt
fo notes sound.wav -o notes.omi
fo additive tracks.txt -o additive.wav
fo f0 sound.wav -o f0.txt
fo harmonic sound.wav -o harmonic.txt
fo edit harmonic.txt --keep-harmonics 1 -o fundamental.wav
```

`fo` is an alias for `fortissimo`.

`fo f0` prints `average_f0` and `median_f0` in Hz along with the voiced-frame count. Peak, track, and F0 files are readable text. `fo track` and `fo harmonic` print the longest tracks with median frequencies. `fo notes` writes an OpenMusic 6 chord-seq `.omi` file: each partial becomes one note at its mean pitch. `--amp-threshold` drops quiet notes; `--density` keeps a whole-file average of notes per second.

## Mac binary

The portable Mac kernel is one universal2 executable, `dist/fortissimo`. It runs on Intel and Apple Silicon. OpenMusic can later store that path in preferences and launch it with arguments, the same way OM-pm2 launches pm2.

Building the binary needs the python.org macOS 64-bit universal2 installer for Python 3.11 or newer. Homebrew Python cannot freeze both architectures.

```bash
scripts/build-macos.sh
dist/fortissimo --help
dist/fortissimo notes sound.wav -o notes.omi
```

The machine that runs `dist/fortissimo` does not need Python, a virtual environment, or Homebrew. If macOS quarantines a downloaded copy, clear that flag with:

```bash
xattr -d com.apple.quarantine dist/fortissimo
```

## Tests


```bash
pytest
```

See `PLAN.md`, `MILESTONES.md`, and `DEMO.md` for the design, acceptance tests, and feature demos.
