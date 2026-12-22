# fortissimo

Offline FFT analysis and resynthesis.

## Setup

Create a virtual environment, install the package, and install pytest for the test suite:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

`pip install -e ".[dev]"` installs fortissimo in editable mode, pytest, and Matplotlib for `ff-plot`. The core package needs NumPy only. To install plotting on its own:

```bash
pip install -e ".[plot]"
```

## CLI

```bash
fortissimo --help
fortissimo --version
fortissimo info sound.wav
fo info sound.wav
fo analyze sound.wav -o analysis.npz
fo resynth analysis.npz -o out.wav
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

`fo` is an alias for `fortissimo`. Waveform and spectrogram images come from `ff-plot`, which needs Matplotlib:

```bash
ff-plot sound.wav
ff-plot analysis.npz --spectrogram -o spec.png
```

`fo f0` prints `average_f0` and `median_f0` in Hz along with the voiced-frame count. Peak, track, and F0 files are readable text. `fo track` and `fo harmonic` print the longest tracks with median frequencies. `fo notes` writes an OpenMusic 6 chord-seq `.omi` file: each partial becomes one note at its mean pitch. `--amp-threshold` drops quiet notes; `--density` keeps a whole-file average of notes per second.

## Mac binary

The portable Mac kernels are two universal2 folders: `dist/fortissimo` for analysis and resynthesis, and `dist/ff-plot` for waveform and spectrogram images. They run on Intel and Apple Silicon. OpenMusic launches `fortissimo` with arguments, the same way OM-pm2 launches pm2.

Building the folders needs the python.org macOS 64-bit universal2 installer for Python 3.11 or newer. Homebrew Python cannot freeze both architectures.

```bash
scripts/build-macos.sh
dist/fortissimo/fortissimo --help
dist/fortissimo/fortissimo notes sound.wav -o notes.omi
dist/ff-plot/ff-plot sound.wav
```

The machine that runs these folders does not need Python, a virtual environment, or Homebrew. If macOS quarantines a downloaded copy, clear that flag with:

```bash
xattr -dr com.apple.quarantine dist/fortissimo
xattr -dr com.apple.quarantine dist/ff-plot
```

## OpenMusic library

`om-ff` is a proof-of-concept library for OpenMusic 6 and later. It exposes `ff:version`, which runs the bundled kernel and returns the string printed by `fortissimo --version`, and `ff:echo`, which runs `echo "Hello, World!"` as a shell-runner control.

Build the Mac kernel, then bundle it into the library:

```bash
scripts/build-macos.sh
scripts/install-om-ff.sh
```

The installer copies `dist/fortissimo` into `om-ff/resources/bin/mac/fortissimo`. OpenMusic runs `om-ff/resources/bin/mac/fortissimo/fortissimo`. Plotting stays in `ff-plot`. The frozen kernel is not stored in git.

Start OpenMusic and load the library from this repo folder, for example with File/New Remote Library. Evaluate `(ff:echo)` or `(ff:version)` in the listener, or add those boxes from the Functions menu. `ff:echo` returns `Hello, World!`. `ff:version` returns `fortissimo 0.0.0`.

## Tests


```bash
pytest
```

See `PLAN.md`, `MILESTONES.md`, and `DEMO.md` for the design, acceptance tests, and feature demos.
