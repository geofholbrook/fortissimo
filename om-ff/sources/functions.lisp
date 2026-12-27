;;;===================================================
;;; om-ff functions
;;;===================================================

(in-package ff)

(defmethod! version ()
  :doc "Return the fortissimo kernel version string.

When the development server is running, asks that server for the
version. Otherwise runs the bundled fortissimo executable with
--version. Returns the printed version, for example \"fortissimo 0.0.4\"."
  (kernel-version))

(defmethod! ping ()
  :doc "POST --version to the fortissimo development server and return the reply.

This checks the same request path used by ff:version, ff:notes, and
ff:spectrum: write a Lisp request, POST it to /run, and read the
response. A successful call returns the version string, for example
\"fortissimo 0.0.4\". If the server is down, or the POST or response
read fails, this function signals an error.

Ping talks only to the development server. Start the server with
ff serve before calling it."
  (ping-dev-server))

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

The sound file must be a mono WAV on disk. When the development server
is running, the command is sent there. Otherwise the bundled kernel
runs. The kernel writes a temporary .omi file in the workspace tmp
folder, under om-ff/, and this function loads that file as a chord-seq."
  (sound-notes sound amp-threshold))

(defmethod! spectrum ((sound sound) &optional (amp-threshold -40))
  :indoc '("an OM sound" "dB below the loudest peak")
  :initvals '(nil -40)
  :doc "Analyze SOUND with fortissimo spectrum and return a chord.

AMP-THRESHOLD keeps partials within that many dB of the loudest peak.
The default is -40, the same as the kernel. Each note lasts 1000 ms.

The sound file must be a mono WAV on disk. When the development server
is running, the command is sent there. Otherwise the bundled kernel
runs. The kernel writes a temporary .omi file in the workspace tmp
folder, under om-ff/, and this function loads that file as a chord."
  (sound-spectrum sound amp-threshold))
