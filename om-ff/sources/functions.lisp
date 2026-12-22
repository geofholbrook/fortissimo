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
