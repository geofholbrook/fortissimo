;;;===================================================
;;; om-ff functions
;;;===================================================

(in-package ff)

(defmethod! version ()
  :doc "Return the fortissimo kernel version string.

Runs the bundled fortissimo executable with --version and returns
the printed version, for example \"fortissimo 0.0.0\"."
  (kernel-version))

(defmethod! echo ()
  :doc "Run echo \"Hello, World!\" and return the printed string.

This is a control function for the shell runner used by ff:version."
  (trim-output (run-shell "echo \"Hello, World!\"")))

(defmethod! notes ((sound sound) &optional (amp-threshold -40))
  :indoc '("an OM sound" "dB below the loudest peak")
  :initvals '(nil -40)
  :doc "Analyze SOUND with fortissimo notes and return a chord-seq.

AMP-THRESHOLD keeps partials within that many dB of the loudest peak.
Birth uses that floor, and death sits 20 dB below it. The default is
-40, the same as the kernel.

The sound file must be a mono WAV on disk. The kernel writes a temporary
.omi file in the workspace tmp folder, under om-ff/, and this function
loads that file as a chord-seq."
  (sound-notes sound amp-threshold))

(defmethod! spectrum ((sound sound) &optional (amp-threshold -40))
  :indoc '("an OM sound" "dB below the loudest peak")
  :initvals '(nil -40)
  :doc "Analyze SOUND with fortissimo spectrum and return a chord.

AMP-THRESHOLD keeps partials within that many dB of the loudest peak.
The default is -40, the same as the kernel. Each note lasts 1000 ms.

The sound file must be a mono WAV on disk. The kernel writes a temporary
.omi file in the workspace tmp folder, under om-ff/, and this function
loads that file as a chord."
  (sound-spectrum sound amp-threshold))
