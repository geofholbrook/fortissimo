# fortissimo milestones

This is the agreement document. Each milestone is done only when its tests pass. Later milestones wait on earlier ones.

**fortissimo** is a Python program for offline FFT analysis and resynthesis. It covers two related jobs that IRCAM split across SuperVP and pm2:

- **Spectral path:** short-time Fourier analysis, then overlap-add resynthesis, with transforms such as time stretch and pitch shift.
- **Partial path:** peak picking, partial tracking, and additive resynthesis.

Csound is out of scope for now. A GUI is out of scope for now. The first working system is a command-line tool plus a Python library, with automated tests on synthetic sounds and a short listening check on real sounds.

The old `fortissimo-old` folder is ignored.

## How a milestone is accepted

A milestone is accepted when all of the following are true:

1. The listed automated tests pass.
2. Any listed listening check has been done, and the result is usable.
3. The command-line interface for that milestone is documented in `--help`.

Synthetic test signals are generated in code: silence, impulse, sine, two sines, linear chirp, and a harmonic tone. Real-sound checks use a short mono WAV, for example a sung vowel or a sustained instrument tone.

Default analysis settings, unless a test says otherwise: 44.1 kHz, Hann window, FFT size 2048, hop 512.

## Milestones

### M0. Project skeleton

Python package, virtual environment, test runner, and a CLI that prints help and version.

**Tests:** `fortissimo --help` exits 0. The empty test suite runs.

### M1. WAV input and output

Read and write mono WAV files as floating-point samples in `[-1, 1]`. Report sample rate, length, and peak amplitude.

**Tests:** Write a known sine, read it back, and recover sample rate, length, and samples within 16-bit quantization error. Reject a missing file with a clear error.

### M2. STFT analysis

Cut the signal into overlapping windowed frames and compute magnitude and phase for each frame. Frame times sit at the window center.

**Tests:** Frame count matches the length/hop formula. A 440 Hz sine has its strongest bin at 440 Hz, within one bin. Silence has near-zero magnitude.

### M3. Identity resynthesis

Rebuild audio from STFT frames by inverse FFT and overlap-add, with no transform.

**Tests:** Analyze then resynthesize a sine, a chirp, and an impulse train. After compensating for window delay, the reconstruction SNR is at least 60 dB on the interior of the file. This is the gate for every later spectral transform.

### M4. Inspection

Write a waveform plot and a spectrogram image from a sound or from stored analysis frames. The plot command lives in `ff-plot`.

**Tests:** Both image files are created and are non-empty. A 440 Hz sine spectrogram shows energy at 440 Hz.

### M5. Constant time stretch

Phase-vocoder time stretch by a constant factor. Pitch stays the same. Duration scales by the factor.

**Tests:** Stretch a 1.0 s, 440 Hz sine by 2.0. Output duration is 2.0 s within one hop. The strongest frequency remains 440 Hz within 2 Hz. Stretch factor 1.0 matches identity resynthesis within the M3 tolerance.

**Listening:** A sustained tone stretched by 2.0 keeps its pitch and does not stutter.

### M6. Constant pitch shift

Shift pitch by a constant ratio while keeping duration. Formant preservation is deferred.

**Tests:** Shift a 440 Hz sine by `2.0`. Duration stays 1.0 s within one hop. The strongest frequency is 880 Hz within 4 Hz. Ratio `1.0` matches identity resynthesis within the M3 tolerance.

**Listening:** A sung vowel shifted up a fifth keeps its length and changes pitch.

### M7. Breakpoint control

Read a text breakpoint file of `time value` pairs. Apply time-varying stretch and time-varying pitch shift, with linear interpolation between points.

**Tests:** A stretch curve that is 1.0 for the first half and 2.0 for the second half produces the expected total duration within two hops. A constant breakpoint file matches the corresponding constant-factor result from M5 or M6.

### M8. Spectral filter and gain

Apply a gain envelope over time, and a frequency-domain filter specified by breakpoint frequency/gain pairs.

**Tests:** Gain `0.5` halves RMS. A low-pass that cuts above 1000 Hz reduces a 2000 Hz sine by at least 40 dB and leaves a 400 Hz sine within 1 dB.

### M9. Peak picking

Find spectral peaks in each frame, with parabolic interpolation of frequency and amplitude.

**Tests:** A two-sine signal at 440 Hz and 1320 Hz yields peaks within 2 Hz of both frequencies in the steady interior frames. A peak threshold drops a weak third sine.

### M10. Partial tracking

Connect peaks across frames into tracks with birth, continuation, and death. Each track point stores time, frequency, amplitude, and phase.

**Tests:** A 440 Hz sine yields one track covering nearly the whole file. A chirp from 400 Hz to 800 Hz yields one track whose frequency rises. Two steady sines yield two tracks. A short gap shorter than the allowed gap length does not split a track.

### M11. Additive resynthesis

Synthesize audio from partial tracks by interpolating frequency and amplitude between frames.

**Tests:** Analyze a 440 Hz sine through M9–M10, then resynthesize. Duration matches within one hop. The strongest frequency is 440 Hz within 2 Hz. A two-sine input comes back as two audible components.

**Listening:** Additive resynthesis of a sustained instrument tone is recognizable as the same pitch and rough timbre.

### M12. Fundamental frequency

Estimate F0 over time for a monophonic harmonic sound, and write it as a breakpoint file.

**Tests:** A harmonic tone with F0 = 220 Hz reports 220 Hz within 2 Hz on steady frames. Unvoiced noise reports unvoiced, or F0 = 0.

### M13. Harmonic partial tracking

Track partials constrained by the F0 curve, as pm2 does for harmonic sounds. Each track carries a harmonic index.

**Tests:** A 220 Hz harmonic tone yields tracks near 220, 440, 660, and 880 Hz, labeled as harmonics 1–4. Inharmonic content far from those frequencies is left out of the harmonic set.

### M14. Partial edits and resynthesis

Simple edits on tracked partials, then additive resynthesis: keep or drop harmonics, transpose partial frequencies, stretch time by resampling the track data.

**Tests:** Dropping all harmonics above 1 leaves a near-sine at F0. Transposing partials by `2.0` doubles those frequencies. Stretching tracks by `2.0` doubles duration.

**Listening:** Removing upper harmonics of a vowel makes it duller; transposing partials changes pitch.

## After M14

These stay off the active list until M0–M14 are accepted:

- Transient detection and transient-preserving time stretch
- Spectral envelope, formants, and pitch shift that keeps the envelope
- Cross-synthesis
- Sinusoidal plus residual / noise separation
- Stereo and multi-channel
- SDIF import and export
- Csound file export
- Graphical interface

## Suggested order of work

M0 → M1 → M2 → M3 is the spectral foundation.  
M4 can follow M2.  
M5 → M6 → M7 → M8 complete the first SuperVP-like transform set.  
M9 → M10 → M11 is the first pm2-like path.  
M12 → M13 → M14 add harmonic analysis and simple partial edits.

M9 can start after M2, in parallel with M5–M8, because peak picking only needs STFT frames.
