# fortissimo2 plan

## Purpose

Build one Python program that can:

1. Analyze a sound with the short-time Fourier transform.
2. Resynthesize it, including time stretch, pitch shift, gain, and filtering.
3. Extract and track partials, then resynthesize by additive synthesis.
4. Estimate F0 and track harmonic partials.

SuperVP is the model for the spectral path. pm2 is the model for the partial path. fortissimo2 reimplements the published analysis and synthesis ideas. It does not wrap, copy, or require the IRCAM binaries.

Csound export is deferred until synthesis or composer workflow actually needs it.

## Scope of the first system

**In**

- Offline processing of sound files
- Mono WAV
- Command-line interface and importable Python library
- Spectral analysis and identity resynthesis
- Constant and breakpoint-controlled stretch and pitch shift
- Gain and spectral filtering
- Peak picking, partial tracking, additive synthesis
- F0 and harmonic partial tracking
- Waveform and spectrogram plots
- Automated tests on synthetic signals

**Out, until the milestones in `MILESTONES.md` are done**

- Csound
- GUI
- Real-time processing
- SuperVP command-line flag compatibility
- Transient preservation, formant-preserving transposition, cross-synthesis
- SDIF
- Stereo

## Design

```
WAV file
   │
   ▼
audio I/O  →  samples, sample rate
   │
   ▼
STFT  →  frames of magnitude, phase, time
   │
   ├── spectral transforms  →  inverse STFT / overlap-add  →  WAV
   │
   └── peaks  →  partial tracks  →  additive synthesis  →  WAV
                    │
                    └── optional F0  →  harmonic tracks
```

Internal analysis stays in memory or in a simple project format such as NumPy `.npz`. Plots and breakpoint text files are the first inspection tools.

The CLI is one program with subcommands, for example:

- `fortissimo2 info sound.wav`
- `fortissimo2 analyze sound.wav -o analysis.npz`
- `fortissimo2 resynth analysis.npz -o out.wav`
- `fortissimo2 stretch sound.wav --factor 2 -o out.wav`
- `fortissimo2 shift sound.wav --ratio 1.5 -o out.wav`
- `fortissimo2 peaks sound.wav -o peaks.txt`
- `fortissimo2 track sound.wav -o tracks.txt`
- `fortissimo2 additive tracks.txt -o out.wav`
- `fortissimo2 f0 sound.wav -o f0.txt`
- `fortissimo2 plot sound.wav --spectrogram -o spec.png`

Exact names can change. The split between analyze, transform, track, and synthesize should stay.

## Libraries

- Python 3
- NumPy and SciPy for arrays, FFT, and windows
- `soundfile` or the standard library plus SciPy for WAV
- Matplotlib for plots
- pytest for tests

A virtual environment lives inside the project. The system Python on this machine does not currently provide NumPy.

## Test method

Each milestone in `MILESTONES.md` names its acceptance tests. The suite should be runnable with one command.

Preferred measurements:

- Duration within one analysis hop
- Frequency of a sine within a stated Hz tolerance
- SNR of identity reconstruction on the interior of the file
- Track count and continuity on synthetic tones and chirps

Listening checks are required only where a number is a poor stand-in for musical usefulness: stretch, pitch shift, additive resynthesis, and partial edits.

IRCAM SuperVP and pm2 may be used as private listening references. They are not test dependencies, and fortissimo2 does not need to match their output sample for sample.

## Implementation notes

Start with identity STFT round-trip before peak picking. The previous attempt stalled because it jumped from a single FFT to peak frequencies.

Use published methods:

- STFT and overlap-add with a COLA window/hop pair
- Phase vocoder for time stretch, using instantaneous frequency
- Pitch shift by stretch plus resampling, or an equivalent spectral method
- Peak interpolation, then nearest-frequency partial tracking with amplitude and frequency gates
- Additive synthesis with linear amplitude interpolation and continuous phase

Keep transforms as operations on frame data, so the same analysis can feed resynthesis, plots, peaks, and tracks.

## Documents

- `MILESTONES.md` — agreement list, acceptance tests, deferred work
- `PLAN.md` — this file: purpose, scope, design, test method

No application code is part of this first pass.
