# om-ff

`om-ff` is the OpenMusic library for fortissimo. It analyzes and transforms sounds from a patch, and returns OpenMusic objects such as sounds, chord-seqs, and break-point functions.

The library runs on OpenMusic 6 and later. Each box uses the fortissimo `ff` icon.

## Load the library

Put the `om-ff` folder where OpenMusic looks for libraries, then load it. A common location is `~/OM/Libraries`. You can also load it from another folder with File/New Remote Library.

After the library loads, the Functions menu shows five groups:

- Analysis
- Transform
- Synthesis
- Utilities
- Kernel

Reload the library after you change the installed version.

The library needs an OpenMusic workspace. Temporary files are written in the workspace tmp folder, under `om-ff/`.

## Sounds and files

Sound inputs must be OpenMusic `sound` objects whose file is a mono WAV on disk. `ff:split-sound` and `ff:join-sounds` also accept PCM WAVs with more than one channel.

Some boxes take a file instead of a sound: an analysis `.npz` file, a group-delay `.npz` file, a tracks text file, or a resonance-model text file. Those inputs accept a pathname or a namestring. `ff:transients` accepts either a sound or the group-delay analysis. `ff:stretch`, `ff:shift`, and `ff:gain` accept either a sound or a tracks text file.

Sound-producing boxes write a WAV in the workspace tmp folder and return a `sound`. Analysis boxes that have no matching OpenMusic object return the pathname of the text or `.npz` file they wrote.

## Development server

Every analysis and transform box requires the fortissimo development server, except `ff:select-transients` and `ff:spectra->chord-seq`. Before a command runs, the library asks the health endpoint. If that endpoint does not answer, the box signals an error that the server is not running.

Start the server from FFBetaTester, or from a terminal with `ff serve`. The server listens on `127.0.0.1:8766`. Set `FORTISSIMO_DEV_URL` when it is on another port.

`ff:ping` uses the same health check and request path. Use it to confirm that OpenMusic can reach the server. `ff:echo` is a local shell check and does not use the server. `ff:select-transients` is also local: it filters a list already returned by `ff:transients`.

## Break-point functions

`ff:stretch`, `ff:shift`, and `ff:gain` accept a constant, a bpf, or a list of pairs. For a time curve, the bpf x values are times in seconds. The library writes those x values unchanged, so a time bpf for these boxes must use seconds.

`ff:filter` accepts a bpf or a list of pairs. The x values are frequencies in Hz. The y values are linear gains.

A pair list looks like `((0 1) (1 1.5) (2 1.5))`.

## Analysis

### `ff:info`

Input: a sound.

Returns `(sample-rate samples duration peak)`. Duration is in seconds.

### `ff:analyze`

Inputs: a sound, optional FFT size, optional hop size in samples.

Returns the pathname of an `.npz` analysis file. The default FFT size is 2048. The default hop is 512.

### `ff:analyze-group-delay`

Inputs: a sound, optional FFT size, optional hop size in samples.

Returns the pathname of a group-delay `.npz` file. The default FFT size is 2048. The default hop is one eighth of the FFT size. Lock this box to reuse the analysis when `ff:transients` is evaluated again.

### `ff:transients`

Inputs: a sound or the pathname from `ff:analyze-group-delay`.

Returns a list of `(time strength)` pairs. Time is in seconds. Strength is the share of frame energy that belongs to the attack, from 0 to 1.

### `ff:select-transients`

Inputs: the list from `ff:transients`, and a keep-ratio from 0 to 1.

Returns the strongest fraction of those pairs, still in time order. A keep-ratio of 0 returns no pairs. A keep-ratio of 1 returns every pair. The default is 0.5. This box is local and does not use the development server.

### `ff:peaks`

Inputs: a sound, optional threshold.

Returns the pathname of a peaks text file. The threshold is a fraction of each frame maximum. The default is 0.01.

### `ff:spectrum`

Inputs: a sound, optional amp-threshold, fa, max-partials, and gate-db.

Returns a list of `(frequency amplitude)` pairs in order of frequency. Frequency is in Hz. Amplitude is linear, where 1 is a full-scale sine.

Amp-threshold keeps partials within that many dB of the loudest peak. The default is -40. Fa is the minimum partial spacing in Hz; the default is 40. Max-partials is the number of loudest partials kept; the default is 40. Gate-db keeps frames within that many dB of the loudest frame; the default is -40.

### `ff:spectra->chord-seq`

Inputs: the list from `ff:spectrum` or a list of those lists, and an optional list of onsets in ms.

Returns a chord-seq with one chord for each spectrum. Each chord lasts until the next onset. One extra onset sets the end of the last chord. Missing onsets repeat the last interval, or 1000 ms if there is none. An empty spectrum leaves a gap.

Pitches are not rounded to a tempered scale; a chord-seq stores them as whole midicents. Velocity is proportional to amplitude, and the loudest partial of all the spectra is 127. This box is local and does not use the development server.

### `ff:modres`

Inputs: a sound, optional amp-threshold, fa, max-partials, and iterations.

Returns the resonance model as a list of `(frequency amplitude bandwidth)` records. Frequency and bandwidth are in Hz. Amplitude is linear, where 1 is a full-scale sine. Edit the list in a patch and pass it to `ff:reson-synth`. The default iteration count is 6. The other defaults match `ff:spectrum`.

### `ff:track`

Inputs: a sound, optional fa, death-db, max-partials, and min-length.

Returns the pathname of a tracks text file. Death-db is the peak floor in dB relative to a full-scale sine; the default is -60. Min-length drops tracks shorter than that many seconds; the default is 0.009. Fa and max-partials default to 40 and 40.

### `ff:notes`

Inputs: a sound, optional amp-threshold, density, fa, and max-partials.

Returns a chord-seq. Each partial becomes one note at its mean pitch.

Amp-threshold keeps partials within that many dB of the loudest peak. Birth uses that floor, and death sits 20 dB below it. The default is -40. Density keeps a whole-file average of notes per second when you set it. Fa and max-partials default to 40 and 40.

### `ff:f0`

Input: a sound.

Returns a bpf. The x values are times in seconds. The y values are frequencies in Hz. Unvoiced frames are 0 Hz.

### `ff:harmonic`

Inputs: a sound, optional number of harmonics.

Returns the pathname of a tracks text file. The default is 8 harmonics.

## Transform

`ff:stretch`, `ff:shift`, and `ff:gain` take a sound and return a sound, or take the pathname of a tracks text file from `ff:track` or `ff:harmonic` and return the pathname of a new tracks file. Chain them, then use `ff:additive` to hear the result.

### `ff:stretch`

Inputs: a sound or tracks file, and a factor, bpf, or list of time-factor pairs.

Stretch changes duration and keeps pitch. A factor of 2 doubles the duration.

### `ff:shift`

Inputs: a sound or tracks file, and a ratio, bpf, or list of time-ratio pairs.

Shift changes pitch and keeps duration. A ratio of 2 raises the pitch by an octave.

### `ff:gain`

Inputs: a sound or tracks file, and a factor, bpf, or list of time-gain pairs.

A factor of 0.5 halves the amplitude. `ff:additive` scales the mix down if a gain takes it past full scale.

### `ff:filter`

Inputs: a sound, and a frequency/gain bpf or pair list.

Returns a sound.

### `ff:resynth`

Input: the pathname of an analysis `.npz` file, such as the file returned by `ff:analyze`.

Returns a sound rebuilt from those STFT frames.

## Synthesis

### `ff:additive`

Input: a chord-seq, or the pathname of a tracks text file, such as the file returned by `ff:track` or `ff:harmonic`.

Returns a mono sound made of sine waves. The mix is scaled down only if it would pass full scale.

- Each note of a chord-seq is one sine with the pitch, onset, and duration of the note. Amplitude is velocity / 127. Each note has 5 ms fades inside its duration to prevent clicks. The sample rate is the one in the OpenMusic audio preferences.
- Each track in a file is one sine that follows the frequency and amplitude points of the track. A file uses its own sample rate.

`ff:oscillators` is deprecated. It calls `ff:additive` and is no longer in the Functions menu.

### `ff:reson-synth`

Inputs: the list from `ff:modres` or the pathname of a resonance-model text file, optional cutoff-db, max-duration, and impulse.

Returns a sound. A list is synthesized at the sample rate in the OpenMusic audio preferences; a file uses its own rate. The default cutoff is -80 dB. The default maximum duration is 30 seconds. The default impulse amplitude is 1.

### `ff:edit`

Inputs: the pathname of a tracks text file, optional keep-harmonics, transpose, and stretch.

Returns a sound. Keep-harmonics keeps harmonics 1 through N. Transpose multiplies partial frequencies by that ratio. Stretch multiplies track times by that factor. Omitted inputs leave the tracks unchanged.

## Utilities

Splitting a sound and joining the pieces gives back the same audio.

### `ff:split-sound`

Input: a sound with markers.

Returns a list of sounds, cut at each marker. The pieces cover the whole sound, including the part before the first marker and the part after the last one, so N markers give N+1 sounds. Markers at the very start, at the end, or past the end make no cut.

### `ff:join-sounds`

Inputs: a list of sounds, and optional markers.

Returns one sound with a marker where each input begins, except at 0. Without the second input, the sounds are placed end to end. The second input sets where each sound begins:

- A list of times in milliseconds, one for each sound in the same order.
- A sound, whose markers are used in time order. The first sound always goes at 0, even if there is no marker there.

Gaps are silent. A sound that lasts past the next marker is not cut: the overlapping parts are added together and limited to full scale, which can distort loud sounds. Extra markers are not used, and too few markers is an error. Markers already on the inputs are not kept. The sounds must be PCM WAVs with the same sample rate, channels, and bit depth.

## Kernel

### `ff:version`

No inputs. Asks the development server for the version and returns the reply, for example `"fortissimo 0.1.0"`. If the health endpoint does not answer, the box signals an error that the server is not running.

### `ff:ping`

No inputs. Asks the development server for the version and returns the reply. If the health endpoint does not answer, the box signals an error that the server is not running.

### `ff:echo`

No inputs. Returns `"Hello, World!"`.

## A first patch

1. Start the development server, then load `om-ff` and open a patch in a workspace.
2. Add a `sound` box and choose a mono WAV file.
3. Connect that sound to `ff:notes`. The default amp-threshold is -40. Evaluate the box to get a chord-seq.
4. Connect the same sound to `ff:spectrum` to get a list of partials, or to `ff:f0` to get a bpf.
5. Connect the sound to `ff:stretch` and set the second input to `2` to double the duration.

If a box reports that the sound has no file on disk, save the sound first. If a box reports that the server is not running, start the server and evaluate the box again.
