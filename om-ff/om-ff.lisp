;;;===================================================
;;;
;;; om-ff
;;; fortissimo kernel for OpenMusic
;;;
;;; Proof of concept: ff:version returns the output of
;;; fortissimo --version.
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
(compile&load (namestring (om-relative-path '("sources") "functions")) t t)

(setf ff::*library-directory*
      (make-pathname :host (pathname-host *load-pathname*)
                     :device (pathname-device *load-pathname*)
                     :directory (pathname-directory *load-pathname*)))

(when *current-lib*
  (AddGenFun2Pack 'ff::version *current-lib* :protect nil)
  (AddGenFun2Pack 'ff::echo *current-lib* :protect nil)
  (AddGenFun2Pack 'ff::ping *current-lib* :protect nil)
  (AddGenFun2Pack 'ff::notes *current-lib* :protect nil)
  (AddGenFun2Pack 'ff::spectrum *current-lib* :protect nil))

(print "
;;;===========================================================================
;;; om-ff
;;; fortissimo kernel for OpenMusic
;;;===========================================================================
")
