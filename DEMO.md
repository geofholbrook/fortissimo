# fortissimo demo guide

This file shows how to try the current command-line features. Activate the virtual environment first:

```bash
source .venv/bin/activate
```

`ff` sends commands to the development server when `ff serve` is running, and to the built kernel otherwise. The commands below use generated mono WAV files in `.tmp/`. You can substitute your own recordings.

Readable analysis files are plain text. Lines starting with `#` are comments or headers.

## Generate demo sounds

Create a few synthetic WAV files for the demos:

```bash
mkdir -p .tmp
python - <<'PY'
from pathlib import Path

import numpy as np

from fortissimo.audio import Audio, write_wav

out = Path(".tmp")
sample_rate = 44100
duration = 1.0
time = np.arange(int(sample_rate * duration)) / sample_rate

def write(name: str, samples: np.ndarray) -> None:
    write_wav(out / name, Audio(samples=samples, sample_rate=sample_rate))

write("sine-440hz-1s.wav", 0.5 * np.sin(2.0 * np.pi * 440.0 * time))

harmonic = np.zeros_like(time)
for partial, amplitude in [(1, 0.45), (2, 0.25), (3, 0.15), (4, 0.10)]:
    harmonic += amplitude * np.sin(2.0 * np.pi * partial * 220.0 * time)
write("harmonic-220hz.wav", harmonic)

write(
    "two-sines.wav",
    0.4 * np.sin(2.0 * np.pi * 440.0 * time)
    + 0.4 * np.sin(2.0 * np.pi * 1320.0 * time),
)

inharmonic = harmonic + 0.2 * np.sin(2.0 * np.pi * 1000.0 * time)
write("inharmonic.wav", inharmonic)
PY
```

That writes:

- `.tmp/sine-440hz-1s.wav` for analysis, stretch, shift, and F0 checks
- `.tmp/harmonic-220hz.wav` for partial tracking, additive resynthesis, and harmonic edits
- `.tmp/two-sines.wav` for peak picking
- `.tmp/inharmonic.wav` for a sound that is only partly harmonic

A real sung vowel or sustained instrument tone can stand in for `harmonic-220hz.wav` in the listening checks.

## Inspect a sound

```bash
ff info .tmp/harmonic-220hz.wav
ff-plot .tmp/harmonic-220hz.wav -o .tmp/harmonic-220hz
```

`info` prints sample rate, sample count, duration, and peak amplitude. `ff-plot` writes a waveform PNG and a spectrogram PNG.

## STFT analysis and identity resynthesis

```bash
ff analyze .tmp/sine-440hz-1s.wav -o .tmp/sine.npz
ff resynth .tmp/sine.npz -o .tmp/sine-resynth.wav
ff-plot .tmp/sine.npz --spectrogram -o .tmp/sine-spec.png
```

The `.npz` file stores magnitude, phase, and frame times. Identity resynthesis should sound like the original.

## Time stretch and pitch shift

```bash
ff stretch .tmp/harmonic-220hz.wav --factor 2 -o .tmp/harmonic-stretch.wav
ff shift .tmp/harmonic-220hz.wav --ratio 1.5 -o .tmp/harmonic-shift.wav
```

Stretch changes duration and keeps pitch. Shift changes pitch and keeps duration. Formants are not preserved yet, so a voice or instrument recording will also change timbre when shifted.

## Breakpoint control

Create `stretch.txt`:

```text
# time stretch_factor
0.0 1.0
1.0 1.0
1.0 1.5
4.0 1.5
```

Then:

```bash
ff stretch .tmp/harmonic-220hz.wav --breakpoints stretch.txt -o .tmp/harmonic-curve.wav
```

The same `--breakpoints` option works with `shift` and `gain`. Times are in seconds. Values are linearly interpolated.

## Gain and filtering

```bash
ff gain .tmp/harmonic-220hz.wav --factor 0.5 -o .tmp/harmonic-quiet.wav
```

Create `lowpass.txt` with frequency/gain pairs:

```text
# frequency_hz gain
0 1.0
1000 1.0
1200 0.0
22050 0.0
```

```bash
ff filter .tmp/two-sines.wav --breakpoints lowpass.txt -o .tmp/two-sines-lowpass.wav
```

The 440 Hz component should remain, and the 1320 Hz component should drop out.

## Peaks and partial tracks

```bash
ff peaks .tmp/harmonic-220hz.wav -o .tmp/harmonic.peaks.txt
ff track .tmp/harmonic-220hz.wav -o .tmp/harmonic.tracks.txt
ff additive .tmp/harmonic.tracks.txt -o .tmp/harmonic-additive.wav
```

`peaks` writes one line per peak:

```text
# time frequency amplitude phase
```

`track` writes one line per track point:

```text
# id time frequency amplitude phase harmonic
```

`harmonic` is `0` for unconstrained tracks. `track` also prints the longest tracks with their median frequencies. A real instrument can produce many short unconstrained tracks; `harmonic` is the better choice for a sustained tone with a clear fundamental. Additive resynthesis rebuilds audio from those tracks. A sustained instrument tone should come back with the same pitch and a simplified timbre.

`--threshold` on `peaks` and `track` drops weak peaks. The default is `0.01` of the frame maximum.

`ff peaks .tmp/two-sines.wav` should report peaks near 440 Hz and 1320 Hz.

## Spectrum and resonance models

```bash
ff spectrum .tmp/harmonic-220hz.wav -o .tmp/harmonic.spectrum.txt
ff spectrum .tmp/harmonic-220hz.wav --format om-chord -o .tmp/harmonic-spectrum.omi
ff modres .tmp/harmonic-220hz.wav -o .tmp/harmonic.modres.txt
ff reson-synth .tmp/harmonic.modres.txt -o .tmp/harmonic-reson.wav
```

`spectrum` builds a gated mean spectrum: frames near the noise floor are dropped, the remaining frames are averaged with energy weights, and peaks are picked on that one spectrum. The file has no time column:

```text
# frequency amplitude
```

`--gate-db` is the frame floor relative to the loudest frame. `--amp-threshold` keeps peaks within that many dB of the loudest peak. Both default to `-40`. A decaying tone with a quiet noisy tail should still report the ringing partials, without a pile of tail noise.

`--format om-chord` writes an OpenMusic 6 chord `.omi` file. Each partial becomes one note lasting 1000 ms. Drag that file onto an OM 6 patch or workspace and open the chord editor.

`modres` estimates a resonance model in the IRCAM modRes / CNMAT style. It matches peaks in two windows, reads bandwidth from the decay between them, and repeats with longer windows. The file is one resonance per line:

```text
# frequency amplitude bandwidth
```

Bandwidth is the 3 dB bandwidth in Hz. A partial that dies quickly has a wider bandwidth than one that rings. Amplitude is the estimated level at the attack, relative to a full-scale sine. Spectrum amplitudes use that same scale. These triples can feed a resonator bank after converting bandwidth to decay rate with `decay_rate = π * bandwidth`.

`reson-synth` rings that bank from one impulse, the same idea as CNMAT `resonators~`. `--cutoff-db` ends the file after the decay falls that far below the peak; the default is `-80`. `--max-duration` caps a very slow decay. If the summed modes would exceed full scale, the whole impulse response is scaled down so the WAV is not clipped. A struck or plucked model should come back as a short decaying tone with the same partials.

## Notes and OpenMusic chord-seq

```bash
ff notes .tmp/harmonic-220hz.wav -o .tmp/harmonic.omi
ff notes .tmp/sine-440hz-1s.wav --amp-threshold -40 -o .tmp/sine.omi
ff notes .tmp/harmonic-220hz.wav --density 8 -o .tmp/harmonic-dense.omi
```

`notes` tracks partials, turns each track into one note at the mean frequency, and writes an OpenMusic 6 `.omi` chord-seq. Drag that file onto an OM 6 patch or workspace and open the chord-seq editor.

Pitches are midicents: A4 is 6900. `--amp-threshold` is in dB relative to the loudest peak. Birth uses that floor, with the frequency-dependent birth curve, and death sits 20 dB below it. The default amp-threshold is `-40`, so the default death floor is `-60`. `--density` is an average over the whole file, not a per-second cap: a 1 s file at density 8 keeps about 8 notes in total.

## Fundamental frequency

```bash
ff f0 .tmp/harmonic-220hz.wav -o .tmp/harmonic.f0.txt
ff f0 .tmp/sine-440hz-1s.wav -o .tmp/sine.f0.txt
```

The command prints a readable summary, including the average and median F0 of voiced frames:

```text
average_f0: 219.923 Hz
median_f0: 219.907 Hz
voiced_frames: 87
frames: 87
wrote: .tmp/harmonic.f0.txt
```

The text file is a breakpoint list of `time f0`. Unvoiced frames are written as `0`.

## Harmonic tracking and partial edits

```bash
ff harmonic .tmp/harmonic-220hz.wav --harmonics 8 -o .tmp/harmonic.harmonic.txt
ff edit .tmp/harmonic.harmonic.txt --keep-harmonics 1 -o .tmp/harmonic-fundamental.wav
ff edit .tmp/harmonic.harmonic.txt --transpose 1.5 -o .tmp/harmonic-fifth.wav
ff edit .tmp/harmonic.harmonic.txt --stretch 2 -o .tmp/harmonic-tracks-stretch.wav
```

`harmonic` uses the F0 curve to keep partials near `n * f0` and labels each track with its harmonic index. `edit` can drop upper harmonics, transpose partial frequencies, or stretch track times, then resynthesizes by additive synthesis.

Keeping only harmonic 1 should leave a near-sine at the fundamental. On a sung vowel, removing upper harmonics should make the sound duller.

## Suggested listening set

- `.tmp/sine-440hz-1s.wav` for analysis, stretch, shift, and F0 checks
- `.tmp/harmonic-220hz.wav` for partial tracking, additive resynthesis, and removing upper harmonics
- `.tmp/inharmonic.wav` for a sound that is only partly harmonic
- a short mono WAV of a sung vowel or sustained instrument, if you want a real-sound check
