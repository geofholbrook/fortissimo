;;;===================================================
;;; om-ff functions
;;;===================================================

(in-package ff)

(defmethod! version ()
  :icon :ff
  :doc "Return the fortissimo kernel version string.

Asks the development server for the version. If the health endpoint
does not answer, this function signals an error that the server is
not running. Returns the printed version, for example \"fortissimo 0.0.4\"."
  (kernel-version))

(defmethod! ping ()
  :icon :ff
  :doc "POST --version to the fortissimo development server and return the reply.

This checks the same request path used by the other ff functions:
ask the health endpoint, write a Lisp request, POST it to /run, and
read the response. A successful call returns the version string, for
example \"fortissimo 0.0.4\". If the health endpoint does not answer,
this function signals an error that the server is not running.

Start the server with ff serve before calling it."
  (ping-dev-server))

(defmethod! echo ()
  :icon :ff
  :doc "Run echo \"Hello, World!\" and return the printed string.

This is a local shell check. It does not use the development server."
  (trim-output (run-shell "echo \"Hello, World!\"")))

(defmethod! info ((sound sound))
  :icon :ff
  :indoc '("an OM sound")
  :initvals '(nil)
  :doc "Report sample rate, length, duration, and peak of SOUND.

Returns (sample-rate samples duration peak). Duration is in seconds.
The sound file must be a mono WAV on disk."
  (sound-info sound))

(defmethod! analyze ((sound sound) &optional fft-size hop)
  :icon :ff
  :indoc '("an OM sound" "FFT size" "hop size in samples")
  :initvals '(nil nil nil)
  :doc "Compute STFT frames from SOUND and return the .npz pathname.

FFT-SIZE and HOP default to the kernel values 2048 and 512 when omitted.
The sound file must be a mono WAV on disk."
  (sound-analyze sound fft-size hop))

(defmethod! analyze-group-delay ((sound sound) &optional fft-size hop)
  :icon :ff
  :indoc '("an OM sound" "FFT size" "hop size in samples")
  :initvals '(nil nil nil)
  :doc "Compute STFT frames and group delay from SOUND and return the .npz pathname.

The file can be passed to ff:transients so detection can run again
without repeating the FFTs. FFT-SIZE defaults to 2048. HOP defaults to
one eighth of the FFT size. The sound file must be a mono WAV on disk."
  (sound-analyze-group-delay sound fft-size hop))

(defmethod! transients ((source t))
  :icon :ff
  :indoc '("an OM sound or group-delay .npz pathname")
  :initvals '(nil)
  :doc "Detect attack transients and return (time strength) pairs.

SOURCE may be a sound, or the pathname returned by ff:analyze-group-delay.
Each pair is a time in seconds and a strength from 0 to 1. Strength is
the share of frame energy that belongs to the attack. Pass the list to
ff:select-transients to keep the strongest fraction. A sound file must
be a mono WAV on disk."
  (source-transients source))

(defmethod! select-transients ((pairs t) &optional (keep-ratio 0.5))
  :icon :ff
  :indoc '("list of (time strength) pairs" "keep ratio from 0 to 1")
  :initvals '(nil 0.5)
  :doc "Keep the strongest KEEP-RATIO fraction of transient pairs.

PAIRS is the list returned by ff:transients. KEEP-RATIO 0 returns no
pairs. KEEP-RATIO 1 returns every pair. The result stays in time order.
This function is local and does not use the development server."
  (select-transient-pairs pairs keep-ratio))

(defmethod! resynth ((path t))
  :icon :ff
  :indoc '("analysis .npz pathname")
  :initvals '(nil)
  :doc "Rebuild a WAV from an analysis .npz file and return a sound.

PATH may be a pathname or a namestring."
  (file-resynth path))

(defmethod! stretch ((sound sound) factor)
  :icon :ff
  :indoc '("an OM sound, or tracks text pathname" "factor, bpf, or time-factor pairs")
  :initvals '(nil 1)
  :doc "Time-stretch SOUND without changing pitch and return a sound.

FACTOR is a constant, a bpf, or a list of (time factor) pairs.
Times are in seconds, the same as the kernel breakpoint files.

SOUND may also be the pathname or namestring of a tracks text file, such
as the one returned by ff:track or ff:harmonic. Point times are stretched.
The result is then the pathname of a new tracks file, which can go to
ff:additive or to another transform. The input file is not changed."
  (sound-stretch sound factor))

(defmethod! stretch ((sound t) factor)
  (file-transform sound factor "stretch" "--factor"))

(defmethod! shift ((sound sound) ratio)
  :icon :ff
  :indoc '("an OM sound, or tracks text pathname" "ratio, bpf, or time-ratio pairs")
  :initvals '(nil 1)
  :doc "Pitch-shift SOUND without changing duration and return a sound.

RATIO is a constant, a bpf, or a list of (time ratio) pairs.
Times are in seconds, the same as the kernel breakpoint files.

SOUND may also be the pathname or namestring of a tracks text file, such
as the one returned by ff:track or ff:harmonic. Frequencies are multiplied by RATIO.
The result is then the pathname of a new tracks file, which can go to
ff:additive or to another transform. The input file is not changed."
  (sound-shift sound ratio))

(defmethod! shift ((sound t) ratio)
  (file-transform sound ratio "shift" "--ratio"))

(defmethod! gain ((sound sound) factor)
  :icon :ff
  :indoc '("an OM sound, or tracks text pathname" "factor, bpf, or time-gain pairs")
  :initvals '(nil 1)
  :doc "Apply a constant or breakpoint gain envelope and return a sound.

FACTOR is a constant, a bpf, or a list of (time gain) pairs.
Times are in seconds, the same as the kernel breakpoint files.

SOUND may also be the pathname or namestring of a tracks text file, such
as the one returned by ff:track or ff:harmonic. Amplitudes are multiplied by FACTOR.
The result is then the pathname of a new tracks file, which can go to
ff:additive or to another transform. The input file is not changed."
  (sound-gain sound factor))

(defmethod! gain ((sound t) factor)
  (file-transform sound factor "gain" "--factor"))

(defmethod! filter ((sound sound) breakpoints)
  :icon :ff
  :indoc '("an OM sound" "frequency/gain bpf or pairs")
  :initvals '(nil nil)
  :doc "Apply a frequency-domain filter and return a sound.

BREAKPOINTS is a bpf or a list of (frequency_hz gain) pairs."
  (sound-filter sound breakpoints))

(defmethod! peaks ((sound sound) &optional threshold)
  :icon :ff
  :indoc '("an OM sound" "peak threshold as a fraction of the frame maximum")
  :initvals '(nil nil)
  :doc "Find interpolated spectral peaks and return the peaks text pathname.

THRESHOLD defaults to the kernel value 0.01 when omitted."
  (sound-peaks sound threshold))

(defmethod! spectrum ((sound sound) &optional (amp-threshold -40) fa max-partials gate-db)
  :icon :ff
  :indoc '("an OM sound"
           "dB below the loudest peak"
           "minimum partial spacing in Hz"
           "loudest partials kept"
           "gate in dB below the loudest frame")
  :initvals '(nil -40 nil nil nil)
  :doc "Analyze SOUND with fortissimo spectrum and return a list.

Each item is a (frequency amplitude) pair. Frequency is in Hz. Amplitude
is linear, where 1 is a full-scale sine. Pass the list to
ff:spectra->chord-seq to get a score.

AMP-THRESHOLD keeps partials within that many dB of the loudest peak.
The default is -40, the same as the kernel.
FA, MAX-PARTIALS, and GATE-DB use the kernel defaults when omitted.

The sound file must be a mono WAV on disk. The command is sent to the
development server. If the health endpoint does not answer, this
function signals an error that the server is not running."
  (sound-spectrum sound amp-threshold fa max-partials gate-db))

(defmethod! spectra->chord-seq ((spectra list) &optional onsets)
  :icon :ff
  :indoc '("list of (frequency amplitude) pairs, or a list of such lists"
           "list of times in ms")
  :initvals '(nil nil)
  :doc "Turn one or more spectra into a chord-seq, with one chord for each.

SPECTRA is the list returned by ff:spectrum, or a list of those lists.

ONSETS gives the start of each chord. Each chord lasts until the next
onset. One extra onset sets the end of the last chord. Missing onsets
repeat the last interval, or 1000 ms if there is none. An empty spectrum
leaves a gap.

Pitches are not rounded to a tempered scale. A chord-seq stores them as
whole midicents. Velocity is proportional to amplitude, and the loudest
partial of all the spectra is 127. This function is local and does not
use the development server."
  (spectra-to-chord-seq spectra onsets))

(defmethod! modres ((sound sound) &optional amp-threshold fa max-partials iterations)
  :icon :ff
  :indoc '("an OM sound"
           "dB below the loudest peak"
           "minimum partial spacing in Hz"
           "loudest partials kept"
           "analysis passes")
  :initvals '(nil nil nil nil nil)
  :doc "Estimate a resonance model and return it as a list.

Each record is (frequency amplitude bandwidth). Frequency and bandwidth
are in Hz. Amplitude is linear, where 1 is a full-scale sine. Edit the
list in a patch and pass it to ff:reson-synth to hear it.

Omitted arguments use the kernel defaults."
  (sound-modres sound amp-threshold fa max-partials iterations))

(defmethod! reson-synth ((path t) &optional cutoff-db max-duration impulse)
  :icon :ff
  :indoc '("list of (frequency amplitude bandwidth) records, or model pathname"
           "decay cutoff in dB"
           "longest output in seconds"
           "impulse amplitude")
  :initvals '(nil nil nil nil)
  :doc "Resynthesize a resonance model from an impulse and return a sound.

PATH may be the list returned by ff:modres, or the pathname or
namestring of a model text file. A list is synthesized at the sample
rate in the OpenMusic audio preferences. A file uses its own rate.
Omitted arguments use the kernel defaults."
  (file-reson-synth path cutoff-db max-duration impulse))

(defmethod! reson-synth ((path list) &optional cutoff-db max-duration impulse)
  (list-reson-synth path cutoff-db max-duration impulse))

(defmethod! track ((sound sound) &optional fa death-db max-partials min-length)
  :icon :ff
  :indoc '("an OM sound"
           "minimum partial spacing in Hz"
           "peak floor in dB"
           "loudest partials kept"
           "minimum track length in seconds")
  :initvals '(nil nil nil nil nil)
  :doc "Connect peaks into partial tracks and return the tracks text pathname.

Omitted arguments use the kernel defaults."
  (sound-track sound fa death-db max-partials min-length))

(defmethod! notes ((sound sound) &optional (amp-threshold -40) density fa max-partials)
  :icon :ff
  :indoc '("an OM sound"
           "dB below the loudest peak"
           "average notes per second"
           "minimum partial spacing in Hz"
           "loudest partials kept")
  :initvals '(nil -40 nil nil nil)
  :doc "Analyze SOUND with fortissimo notes and return a chord-seq.

AMP-THRESHOLD keeps partials within that many dB of the loudest peak.
Birth uses that floor, and death sits 20 dB below it. The default is
-40, the same as the kernel. DENSITY, FA, and MAX-PARTIALS use the
kernel defaults when omitted.

The sound file must be a mono WAV on disk. The command is sent to the
development server. If the health endpoint does not answer, this
function signals an error that the server is not running. The server
writes a temporary .omi file in the workspace tmp folder, under
om-ff/, and this function loads that file as a chord-seq."
  (sound-notes sound amp-threshold density fa max-partials))

(defmethod! additive ((path t))
  :icon :ff
  :indoc '("chord-seq, or tracks text pathname")
  :initvals '(nil)
  :doc "Synthesize sine waves and return a mono sound.

PATH may be a chord-seq, or the pathname or namestring of a tracks text
file, such as the one returned by ff:track or ff:harmonic.

Each note of a chord-seq is one sine with the pitch, onset, and duration
of the note. Amplitude is velocity / 127. Each note has 5 ms fades inside
its duration to prevent clicks. The sample rate is the one in the
OpenMusic audio preferences.

Each track in a file is one sine that follows the frequency and amplitude
points of the track. A file uses its own sample rate.

The mix is scaled down only if it would pass full scale. The command is
sent to the development server."
  (file-additive path))

(defmethod! additive ((path om::chord-seq))
  (chord-seq-additive path))

(defmethod! oscillators ((source t))
  :icon :ff
  :indoc '("chord-seq, or tracks text pathname")
  :initvals '(nil)
  :doc "Deprecated. Use ff:additive, which gives the same result."
  (additive source))

(defmethod! f0 ((sound sound))
  :icon :ff
  :indoc '("an OM sound")
  :initvals '(nil)
  :doc "Estimate fundamental frequency and return a bpf.

The bpf x values are times in seconds. The y values are frequencies
in Hz. Unvoiced frames are 0 Hz."
  (sound-f0 sound))

(defmethod! harmonic ((sound sound) &optional harmonics)
  :icon :ff
  :indoc '("an OM sound" "number of harmonics")
  :initvals '(nil nil)
  :doc "Track harmonic partials and return the tracks text pathname.

HARMONICS defaults to the kernel value 8 when omitted."
  (sound-harmonic sound harmonics))

(defmethod! edit ((path t) &optional keep-harmonics transpose stretch)
  :icon :ff
  :indoc '("tracks text pathname"
           "keep harmonics 1 through N"
           "frequency ratio"
           "time stretch factor")
  :initvals '(nil nil nil nil)
  :doc "Edit partial tracks, resynthesize, and return a sound.

PATH may be a pathname or a namestring. Omitted arguments leave the
tracks unchanged."
  (file-edit path keep-harmonics transpose stretch))

(defmethod! split-sound ((sound sound))
  :icon :ff
  :indoc '("an OM sound with markers")
  :initvals '(nil)
  :doc "Cut SOUND at each of its markers and return a list of sounds.

The pieces cover the whole sound, including the part before the first
marker and the part after the last one. N markers give N+1 sounds.
Markers at the very start, at the end, or past the end make no cut. A
sound with no markers gives a list of one sound.

ff:join-sounds does the reverse. The sound file must be a PCM WAV on
disk, with any number of channels. Samples are copied unchanged. The
command is sent to the development server."
  (split-sound-at-markers sound))

(defmethod! join-sounds ((sounds list) &optional markers)
  :icon :ff
  :indoc '("list of OM sounds" "list of times in ms, or a sound with markers")
  :initvals '(nil nil)
  :doc "Join SOUNDS into one sound with markers.

Without MARKERS, the sounds are placed end to end. Otherwise MARKERS says
where each sound begins:
- a list of times in milliseconds, one for each sound in the same order
- a sound, whose markers are used in time order. The first sound always
  goes at 0, even if there is no marker there.

Gaps are silent. A sound that lasts past the next marker is not cut: the
overlapping parts are added together, and limited to full scale. Extra
markers are not used. Too few markers is an error.

The result has a marker, in seconds, where each sound begins, except at
0. Markers already on the input sounds are not kept.

ff:split-sound does the reverse. The sound files must be PCM WAVs on
disk with the same sample rate, channels, and bit depth. The command is
sent to the development server."
  (join-sounds-with-markers sounds markers))
