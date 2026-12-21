# fortissimo demo guide

This file shows how to try the current command-line features. Activate the virtual environment first:

```bash
source .venv/bin/activate
```

`fo` is an alias for `fortissimo`. Replace the example paths with your own mono WAV files if you want. The files in `examples/originals/` are a convenient set.

Readable analysis files are plain text. Lines starting with `#` are comments or headers.

## Inspect a sound

```bash
fo info examples/originals/clarinet.A3.wav
fo plot examples/originals/clarinet.A3.wav -o examples/outputs/clarinet.A3
```

`info` prints sample rate, sample count, duration, and peak amplitude. `plot` writes a waveform PNG and a spectrogram PNG.

## STFT analysis and identity resynthesis

```bash
fo analyze examples/originals/sine-440hz-1s.wav -o .tmp/sine.npz
fo resynth .tmp/sine.npz -o .tmp/sine-resynth.wav
fo plot .tmp/sine.npz --spectrogram -o .tmp/sine-spec.png
```

The `.npz` file stores magnitude, phase, and frame times. Identity resynthesis should sound like the original.

## Time stretch and pitch shift

```bash
fo stretch examples/originals/clarinet.A3.wav --factor 2 -o .tmp/clarinet-stretch.wav
fo shift examples/originals/vocalChord.wav --ratio 1.5 -o .tmp/vocal-shift.wav
```

Stretch changes duration and keeps pitch. Shift changes pitch and keeps duration. Formants are not preserved yet, so a voice or clarinet will also change timbre when shifted.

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
fo stretch examples/originals/clarinet.A3.wav --breakpoints stretch.txt -o .tmp/clarinet-curve.wav
```

The same `--breakpoints` option works with `shift` and `gain`. Times are in seconds. Values are linearly interpolated.

## Gain and filtering

```bash
fo gain examples/originals/A_minor.wav --factor 0.5 -o .tmp/A_minor-quiet.wav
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
fo filter examples/originals/A_minor.wav --breakpoints lowpass.txt -o .tmp/A_minor-lowpass.wav
```

## Peaks and partial tracks

```bash
fo peaks examples/originals/clarinet.A3.wav -o .tmp/clarinet.peaks.txt
fo track examples/originals/clarinet.A3.wav -o .tmp/clarinet.tracks.txt
fo additive .tmp/clarinet.tracks.txt -o .tmp/clarinet-additive.wav
```

`peaks` writes one line per peak:

```text
# time frequency amplitude phase
```

`track` writes one line per track point:

```text
# id time frequency amplitude phase harmonic
```

`harmonic` is `0` for unconstrained tracks. `track` also prints the longest tracks with their median frequencies. A real instrument can produce many short unconstrained tracks; `harmonic` is the better choice for a sustained clarinet or vowel. Additive resynthesis rebuilds audio from those tracks. A sustained instrument tone should come back with the same pitch and a simplified timbre.

`--threshold` on `peaks` and `track` drops weak peaks. The default is `0.01` of the frame maximum.

## Fundamental frequency

```bash
fo f0 examples/originals/clarinet.A3.wav -o .tmp/clarinet.f0.txt
fo f0 examples/originals/vocalChord.wav -o .tmp/vocal.f0.txt
```

The command prints a readable summary, including the average and median F0 of voiced frames:

```text
average_f0: 222.250 Hz
median_f0: 222.341 Hz
voiced_frames: 294
frames: 300
wrote: .tmp/clarinet.f0.txt
```

The text file is a breakpoint list of `time f0`. Unvoiced frames are written as `0`.

## Harmonic tracking and partial edits

```bash
fo harmonic examples/originals/clarinet.A3.wav --harmonics 8 -o .tmp/clarinet.harmonic.txt
fo edit .tmp/clarinet.harmonic.txt --keep-harmonics 1 -o .tmp/clarinet-fundamental.wav
fo edit .tmp/clarinet.harmonic.txt --transpose 1.5 -o .tmp/clarinet-fifth.wav
fo edit .tmp/clarinet.harmonic.txt --stretch 2 -o .tmp/clarinet-tracks-stretch.wav
```

`harmonic` uses the F0 curve to keep partials near `n * f0` and labels each track with its harmonic index. `edit` can drop upper harmonics, transpose partial frequencies, or stretch track times, then resynthesizes by additive synthesis.

Keeping only harmonic 1 should leave a near-sine at the fundamental. Removing upper harmonics of a vowel should make it duller.

## Suggested listening set

- `sine-440hz-1s.wav` for analysis, stretch, shift, and F0 checks
- `clarinet.A3.wav` for partial tracking and additive resynthesis
- `vocalChord.wav` for F0, harmonic tracking, and removing upper harmonics
- `WinchesterBell.wav` for a sound that is only partly harmonic
