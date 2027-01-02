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
ff analyze-group-delay sound.wav -o group-delay.npz
ff transients sound.wav -o markers.txt
ff transients group-delay.npz -o markers.txt
ff select-transients markers.txt --keep-ratio 0.5 -o selected.txt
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
ff split sound.wav --times 500,1200 -o piece.wav
ff join a.wav b.wav -o joined.wav
ff join a.wav b.wav --times 0,1000 -o joined.wav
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

`ff transients` writes two columns: time in seconds and strength from 0 to 1. `ff select-transients` keeps the strongest keep-ratio fraction of those pairs. `ff f0` prints `average_f0` and `median_f0` in Hz along with the voiced-frame count. Peak, track, and F0 files are readable text. `ff spectrum` writes one gated mean spectrum of frequencies and amplitudes, with no time column. `--format om-chord` writes an OpenMusic 6 chord `.omi` file instead; each partial becomes one note lasting 1000 ms. `ff modres` writes a resonance model of frequencies, amplitudes, and 3 dB bandwidths. `ff reson-synth` resynthesizes that model from an initial impulse and ends the file when the decay falls to the cutoff. `ff additive` mixes one sine wave for each track in a tracks file, following its frequency and amplitude points. The file can come from `ff track` or `ff harmonic`, or be written by hand; without `n_samples` in the header, the sound ends at the last point. `ff stretch`, `ff shift`, and `ff gain` also take a tracks `.txt` file and write a new tracks file. `ff track` and `ff harmonic` print the longest tracks with median frequencies. `ff notes` writes an OpenMusic 6 chord-seq `.omi` file: each partial becomes one note at its mean pitch. `--amp-threshold` keeps partials within that many dB of the loudest peak, and sets birth and death from the same floor; `--density` keeps a whole-file average of notes per second. `ff split` cuts a PCM WAV at times in ms and writes numbered files such as `piece-001.wav`. `ff join` joins PCM WAVs of the same format, end to end or with each file starting at a time in ms; overlapping files are mixed and limited to full scale. Both accept any number of channels.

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

End-user documentation for the library is in [`om-ff/README.md`](om-ff/README.md).

`om-ff` is a library for OpenMusic 6 and later. Each analysis command of the fortissimo kernel has a matching function. The boxes use a Bravura `ff` icon. Every analysis and transform box requires the development server. If the health endpoint does not answer, the box signals an error that the server is not running. `ff:version` asks that server for the version and returns the string printed by `fortissimo --version`. `ff:echo` runs `echo "Hello, World!"` as a local shell check. `ff:notes` takes a sound and an optional amp-threshold, and may also take density, fa, and max-partials; it runs `fortissimo notes` into a workspace tmp folder and returns a chord-seq. `ff:spectrum` takes a sound and an optional amp-threshold, and may also take fa, max-partials, and gate-db; it runs `fortissimo spectrum` and returns a list of `(frequency amplitude)` pairs. `ff:spectra->chord-seq` turns one or more of those lists into a chord-seq, with optional onsets in ms. The default amp-threshold is `-40`, the same as the kernel.

The other functions follow the same runner. Sound-producing commands return an OM sound. `ff:info` returns `(sample-rate samples duration peak)`. `ff:f0` returns a bpf of time in seconds and frequency in Hz. `ff:analyze`, `ff:analyze-group-delay`, `ff:peaks`, `ff:track`, and `ff:harmonic` return the output pathname. `ff:modres` returns a list of `(frequency amplitude bandwidth)` records. `ff:transients` takes a sound or a group-delay analysis and returns `(time strength)` pairs. `ff:select-transients` keeps the strongest keep-ratio fraction of those pairs. `ff:stretch`, `ff:shift`, and `ff:gain` take a constant, a bpf, or a list of pairs; bpf times are in seconds. They transform a sound into a sound, or a tracks pathname into a new tracks pathname. `ff:filter` takes a frequency/gain bpf or pair list. `ff:resynth`, `ff:additive`, and `ff:edit` take a pathname or namestring. `ff:reson-synth` takes the list from `ff:modres`, or a model pathname. `ff:additive` also takes a chord-seq and mixes one sine for each note into a sound. `ff:oscillators` is deprecated and calls `ff:additive`. `ff:split-sound` cuts a sound at its markers into a list of sounds, and `ff:join-sounds` joins a list into one sound with markers, end to end or at given times in ms or at the markers of another sound. Optional inputs use the kernel defaults when they are omitted. No function takes more than five inputs. `ff serve` is not wrapped; start the development server from the terminal or from FFBetaTester.

Build the Mac kernel, then bundle it into the library:

```bash
scripts/build-macos.sh
scripts/install-om-ff.sh
```

The installer copies `dist/fortissimo` into `om-ff/resources/bin/mac/fortissimo`. Plotting stays in `ff-plot`. The frozen kernel is not stored in git. The om-ff boxes send their commands to the development server at `http://127.0.0.1:8766`.

`ff:ping` POSTs `--version` to that server and returns the reply, which checks the full request path from OpenMusic. `ff:echo` stays a local shell command. Set `FORTISSIMO_DEV_URL` when the server is on another port. Reload the library after the Lisp sources change. Start the server before evaluating an om-ff analysis or transform box.

Start OpenMusic and load the library from this repo folder, for example with File/New Remote Library. The Functions menu groups the boxes under Analysis, Transform, Synthesis, Utilities, and Kernel. Evaluate `(ff:echo)`, `(ff:ping)`, or `(ff:version)` in the listener, or add those boxes from the Functions menu. `ff:echo` returns `Hello, World!`. With `ff serve` running, `ff:ping` returns `fortissimo 0.1.0`. `ff:version` returns `fortissimo 0.1.0`. Connect a mono WAV sound to `ff:notes` to get a chord-seq, to `ff:spectrum` to get a list of partials, to `ff:stretch` with a factor to get a sound, or to `ff:f0` to get a bpf. Temporary files are written under the workspace tmp folder, in `om-ff/`. Rebuild the library icon with `python3 scripts/make-ff-icons.py` when Bravura is installed.

## FFBetaTester

`FFBetaTester` is a Mac app for trying tagged versions. It keeps the fortissimo source in `~/Library/Application Support/fortissimo`. Testers do not choose that location, and they do not need a GitHub account or a separate Python install. The app bundles its own Python, creates `.venv` there, and can start the development server.

The OpenMusic libraries folder defaults to `~/OM/Libraries`. Choose a different folder if the libraries live somewhere else. The app puts a real copy of `om-ff` in that folder, not a link. It asks before replacing an `om-ff` that it did not put there. It replaces its own copy without asking when the version changes, so edits made inside that copy are lost.

The app icon is the same Bravura `ff` mark with a Greek beta as a subscript. Rebuild the icon with `python3 scripts/make-ff-icons.py`.

Build the app, then open it:

```bash
scripts/build-ff-beta-tester.sh
open dist/FFBetaTester.app
```

Install or Check Out switches the source to the selected tag. Start Server launches `ff serve` from that copy. The indicator is on while `http://127.0.0.1:8766/health` answers. Reload om-ff in OpenMusic after a version change.

The window shows one line for each task in progress, such as fetching tags, installing Python packages, or copying om-ff. A task that fails keeps its line, in red, until it runs again. The log below lists every message since the app was opened.

## Tests


```bash
pytest
```

See `PLAN.md`, `MILESTONES.md`, and `DEMO.md` for the design, acceptance tests, and feature demos.
