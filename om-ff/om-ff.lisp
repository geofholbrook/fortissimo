;;;===================================================
;;;
;;; om-ff
;;; fortissimo kernel for OpenMusic
;;;
;;; Compatible with OpenMusic 6 and later.
;;;
;;;===================================================

(unless (find-package "FF")
  (defpackage "FF"
    (:use "COMMON-LISP" "CL-USER" "OM-API" "LISPWORKS" "HCL" "OM-LISP" "OM")
    (:shadow "VERSION")))

(in-package om)

(compile&load (namestring (om-relative-path '("sources") "kernel")) t t)
(compile&load (namestring (om-relative-path '("sources") "markers")) t t)
(compile&load (namestring (om-relative-path '("sources") "resonances")) t t)
(compile&load (namestring (om-relative-path '("sources") "spectra")) t t)
(compile&load (namestring (om-relative-path '("sources") "oscillators")) t t)
(compile&load (namestring (om-relative-path '("sources") "functions")) t t)

(when *current-lib*
  (fill-library
   '(("Analysis" nil nil (ff::info ff::analyze ff::analyze-group-delay ff::transients
                          ff::select-transients ff::peaks ff::spectrum
                          ff::spectra->chord-seq ff::modres
                          ff::track ff::notes ff::f0 ff::harmonic) nil)
     ("Transform" nil nil (ff::stretch ff::shift ff::gain ff::filter ff::resynth) nil)
     ("Synthesis" nil nil (ff::additive ff::reson-synth ff::oscillators ff::edit) nil)
     ("Utilities" nil nil (ff::split-sound ff::join-sounds) nil)
     ("Kernel" nil nil (ff::version ff::ping ff::echo) nil))))

(print "
;;;===========================================================================
;;; om-ff
;;; fortissimo kernel for OpenMusic
;;;===========================================================================
")
