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
ff info sound.wav
ff analyze sound.wav -o analysis.npz
ff resynth analysis.npz -o out.wav
ff stretch sound.wav --factor 2 -o stretch.wav
ff shift sound.wav --ratio 1.5 -o shift.wav
ff stretch sound.wav --breakpoints stretch.txt -o stretch.wav
ff gain sound.wav --factor 0.5 -o gain.wav
ff filter sound.wav --breakpoints lowpass.txt -o filter.wav
ff peaks sound.wav -o peaks.txt
ff spectrum sound.wav -o spectrum.txt
ff spectrum sound.wav --format om-chord -o spectrum.omi
ff modres sound.wav -o modres.txt
ff reson-synth modres.txt -o reson.wav
ff track sound.wav -o tracks.txt
ff notes sound.wav -o notes.omi
ff additive tracks.txt -o additive.wav
ff f0 sound.wav -o f0.txt
ff harmonic sound.wav -o harmonic.txt
ff edit harmonic.txt --keep-harmonics 1 -o fundamental.wav
```

`ff` sends each command to the development server when that server is running. When the server is down, `ff` runs the built kernel at `dist/fortissimo/fortissimo`, or the file named by `FORTISSIMO_BIN` when that file exists. `fortissimo` always runs the installed package directly.

Start the server from a checkout so source edits apply on the next call without rebuilding the kernel:

```bash
ff serve
```

The server listens on `127.0.0.1:8766`. In another terminal, `ff info sound.wav` sends the command to that process. Stop the server with Ctrl-C. Set `FORTISSIMO_DEV_URL` when the server is on another port.

Waveform and spectrogram images come from `ff-plot`, which needs Matplotlib:

```bash
ff-plot sound.wav
ff-plot analysis.npz --spectrogram -o spec.png
```

The experimental notes GUI is a local web page. Open a WAV with:

```bash
ff-gui sound.wav
```

`ff f0` prints `average_f0` and `median_f0` in Hz along with the voiced-frame count. Peak, track, and F0 files are readable text. `ff spectrum` writes one gated mean spectrum of frequencies and amplitudes, with no time column. `--format om-chord` writes an OpenMusic 6 chord `.omi` file instead; each partial becomes one note lasting 1000 ms. `ff modres` writes a resonance model of frequencies, amplitudes, and 3 dB bandwidths. `ff reson-synth` resynthesizes that model from an initial impulse and ends the file when the decay falls to the cutoff. `ff track` and `ff harmonic` print the longest tracks with median frequencies. `ff notes` writes an OpenMusic 6 chord-seq `.omi` file: each partial becomes one note at its mean pitch. `--amp-threshold` keeps partials within that many dB of the loudest peak, and sets birth and death from the same floor; `--density` keeps a whole-file average of notes per second.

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

`om-ff` is a library for OpenMusic 6 and later. It exposes `ff:version`, which runs the bundled kernel and returns the string printed by `fortissimo --version`; `ff:echo`, which runs `echo "Hello, World!"` as a shell-runner control; `ff:notes`, which takes a sound and an optional amp-threshold, runs `fortissimo notes` into a workspace tmp folder, and returns a chord-seq; and `ff:spectrum`, which takes a sound and an optional amp-threshold, runs `fortissimo spectrum --format om-chord`, and returns a chord. Each spectrum note lasts 1000 ms. The default amp-threshold is `-40`, the same as the kernel.

Build the Mac kernel, then bundle it into the library:

```bash
scripts/build-macos.sh
scripts/install-om-ff.sh
```

The installer copies `dist/fortissimo` into `om-ff/resources/bin/mac/fortissimo`. OpenMusic runs `om-ff/resources/bin/mac/fortissimo/fortissimo`. Plotting stays in `ff-plot`. The frozen kernel is not stored in git.

While `ff serve` is running, `ff:version`, `ff:notes`, and `ff:spectrum` send their kernel command to `http://127.0.0.1:8766` instead of the bundled executable. `ff:ping` POSTs `--version` to that server and returns the reply, which checks the full request path from OpenMusic. `ff:echo` stays a local shell command. Set `FORTISSIMO_DEV_URL` when the server is on another port. Reload the library after the Lisp sources change.

Start OpenMusic and load the library from this repo folder, for example with File/New Remote Library. Evaluate `(ff:echo)`, `(ff:ping)`, or `(ff:version)` in the listener, or add those boxes from the Functions menu. `ff:echo` returns `Hello, World!`. With `ff serve` running, `ff:ping` returns `fortissimo 0.0.4`. `ff:version` returns `fortissimo 0.0.4`. Connect a mono WAV sound to `ff:notes` to get a chord-seq, or to `ff:spectrum` to get a chord. The optional second input is the amp-threshold in dB. Temporary `.omi` files are written under the workspace tmp folder, in `om-ff/`.

## FFBetaTester

`FFBetaTester` is a Mac app for trying tagged versions. It keeps the fortissimo source in `~/Library/Application Support/fortissimo`. Testers do not choose that location, and they do not need a GitHub account or a separate Python install. The app bundles its own Python, creates `.venv` there, and can start the development server.

The OpenMusic libraries folder defaults to `~/OM/Libraries`. Choose a different folder if the libraries live somewhere else. The app links `om-ff` from the installed source into that folder, and asks before replacing an existing `om-ff`.

Build the app, then open it:

```bash
scripts/build-ff-beta-tester.sh
open dist/FFBetaTester.app
```

Install or Check Out switches the source to the selected tag. Start Server launches `ff serve` from that copy. The indicator is on while `http://127.0.0.1:8766/health` answers. Reload om-ff in OpenMusic after a version change.

## Tests


```bash
pytest
```

See `PLAN.md`, `MILESTONES.md`, and `DEMO.md` for the design, acceptance tests, and feature demos.
