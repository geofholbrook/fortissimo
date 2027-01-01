;;; Checks om-ff/sources/resonances.lisp outside OpenMusic.
;;; Usage: sbcl --script om_ff_resonances_check.lisp SOURCES-DIR WORK-DIR PYTHON
;;; WORK-DIR holds the model file written by test_om_ff_resonances.py.

(defpackage "OM" (:use "COMMON-LISP"))
(defpackage "FF" (:use "COMMON-LISP"))
(in-package ff)

;;; Stand-ins for OpenMusic and the kernel.lisp helpers. Sounds are pathnames.
(defclass sound () ())
(defvar om::*audio-sr* 22050)
(defvar *work-dir* (third sb-ext:*posix-argv*))
(defun tmp-output-path (source suffix type)
  (pathname (format nil "~Aout/~A-~A.~A" *work-dir* (pathname-name source) suffix type)))
(defun optional-flag (flag value)
  (when value (list flag (princ-to-string value))))
(defun run-ff (args)
  "Run fortissimo directly instead of through the development server."
  (let ((process (sb-ext:run-program (fourth sb-ext:*posix-argv*)
                                     (list* "-m" "fortissimo" args))))
    (unless (= 0 (sb-ext:process-exit-code process))
      (error "fortissimo failed"))))
(defun sound-from-kernel (path stdout command)
  (declare (ignore stdout command))
  (or (probe-file path) (error "no file ~A" path)))

(dolist (name '("markers" "resonances"))
  (load (format nil "~A~A.lisp" (second sb-ext:*posix-argv*) name)))

(defun check (label ok)
  (unless ok
    (format t "FAILED: ~A~%" label)
    (sb-ext:exit :code 1)))
(defun fails-p (function)
  (handler-case (progn (funcall function) nil) (error () t)))

(ensure-directories-exist (format nil "~Aout/" *work-dir*))

(let ((model (load-resonances (format nil "~Amodel.txt" *work-dir*))))
  (check "load" (equal model '((440.0 0.5 2.0) (1000.25 0.25 8.5))))
  ;; Transpose the model by an octave, as a patch would.
  (let* ((edited (mapcar #'(lambda (r) (cons (* 2 (first r)) (rest r))) model))
         (first-sound (list-reson-synth edited))
         (second-sound (list-reson-synth model -40 0.5 0.5)))
    (check "new file each time" (not (equal first-sound second-sound)))
    (format t "~A~%~A~%" (namestring first-sound) (namestring second-sound))))

(let ((path (format nil "~Aout/round-trip.txt" *work-dir*)))
  (write-resonances path '((440 1/4 2.5d0)) 48000)
  (check "number types" (equal (load-resonances path) '((440.0 0.25 2.5)))))

(dolist (bad '(nil ((440 0.5)) ((440 0.5 2 1)) ((440 "loud" 2)) (440 0.5 2)))
  (check "bad model" (fails-p #'(lambda () (check-resonances bad)))))
(check "bad line" (fails-p #'(lambda () (parse-resonance-line "440 0.5"))))
(check "kernel rejects zero bandwidth"
       (fails-p #'(lambda () (list-reson-synth '((440 0.5 0))))))
(format t "ok~%")
