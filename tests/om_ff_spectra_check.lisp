;;; Checks om-ff/sources/spectra.lisp and additive.lisp outside OpenMusic.
;;; Usage: sbcl --script om_ff_spectra_check.lisp SOURCES-DIR WORK-DIR PYTHON
;;; WORK-DIR holds the spectrum file written by test_om_ff_spectra.py.

(defpackage "OM" (:use "COMMON-LISP"))
(defpackage "FF" (:use "COMMON-LISP"))
(in-package ff)

;;; Stand-ins for OpenMusic and the kernel.lisp helpers. Sounds are pathnames.
(defclass sound () ())
(defclass om::chord-seq ()
  ((lmidic :initarg :lmidic :reader om::lmidic)
   (lonset :initarg :lonset :reader om::lonset)
   (ldur :initarg :ldur :reader om::ldur)
   (lvel :initarg :lvel :reader om::lvel)
   (loffset :initarg :loffset :reader om::loffset)))
;; Like OpenMusic, round the pitches and give every note an offset.
(defmethod initialize-instance :after ((self om::chord-seq) &key)
  (with-slots (lmidic loffset) self
    (setf lmidic (mapcar #'(lambda (chord) (mapcar #'round chord)) lmidic))
    (unless (slot-boundp self 'loffset)
      (setf loffset (mapcar #'(lambda (chord) (mapcar (constantly 0) chord)) lmidic)))))
(defun om::f->mc (freq approx)
  (assert (eql approx 0))
  (+ 6900 (* 1200 (log (/ freq 440.0) 2))))
(defun om::mc->f (midic) (* 440.0 (expt 2.0 (/ (- midic 6900) 1200.0))))
(defvar om::*audio-sr* 22050)
(defvar *work-dir* (third sb-ext:*posix-argv*))
(defun tmp-output-path (source suffix type)
  (pathname (format nil "~Aout/~A-~A.~A" *work-dir* (pathname-name source) suffix type)))
(defun run-ff (args)
  "Run fortissimo directly instead of through the development server."
  (let ((process (sb-ext:run-program (fourth sb-ext:*posix-argv*)
                                     (list* "-m" "fortissimo" args))))
    (unless (= 0 (sb-ext:process-exit-code process))
      (error "fortissimo failed"))))
(defun sound-from-kernel (path stdout command)
  (declare (ignore stdout command))
  (or (probe-file path) (error "no file ~A" path)))

(dolist (name '("markers" "spectra" "additive"))
  (load (format nil "~A~A.lisp" (second sb-ext:*posix-argv*) name)))

(defun check (label ok)
  (unless ok
    (format t "FAILED: ~A~%" label)
    (sb-ext:exit :code 1)))
(defun fails-p (function)
  (handler-case (progn (funcall function) nil) (error () t)))

(ensure-directories-exist (format nil "~Aout/" *work-dir*))

(let* ((spectrum (load-spectrum (format nil "~Aspectrum.txt" *work-dir*)))
       (single (spectra-to-chord-seq spectrum)))
  (check "load" (equal spectrum '((440.0 0.5) (1000.25 0.25))))
  (check "midics" (equal (om::lmidic single) '((6900 8322))))
  (check "velocities" (equal (om::lvel single) '((127 64))))
  (check "default time" (equal (om::lonset single) '(0 1000)))
  (check "default duration" (equal (om::ldur single) '((1000 1000)))))

;; An empty spectrum leaves a gap. Velocities share one scale.
(let ((seq (spectra-to-chord-seq '(((440 0.2)) () ((880 0.1) (1760 0))) '(100 400 600 1500))))
  (check "gap onsets" (equal (om::lonset seq) '(100 600 1500)))
  (check "gap durations" (equal (om::ldur seq) '((300) (900 900))))
  (check "shared scale" (equal (om::lvel seq) '((127) (64 1)))))

(check "last interval repeats" (equal (chord-times '(0 250) 3) '(0 250 500 750)))
(check "extra onsets" (equal (chord-times '(0 250 300 900) 2) '(0 250 300)))
(dolist (bad '((0 0) (500 100) (-5 100) (0 "x") 5))
  (check "bad onsets" (fails-p #'(lambda () (chord-times bad 2)))))
(dolist (bad '(nil (nil) (440 0.5) ((440)) ((0 0.5)) ((440 -1)) (((440 "loud")))))
  (check "bad spectrum" (fails-p #'(lambda () (spectra-to-chord-seq bad)))))

(let ((seq (make-instance 'om::chord-seq :lmidic '((6900) (8100 5700)) :lonset '(0 500 1500)
                                         :ldur '((500) (1000 250)) :lvel '((127) (64 32))
                                         :loffset '((0) (0 100)))))
  (let ((tracks (chord-seq-tracks seq)))
    (check "one track per note" (= (length tracks) 3))
    (check "note track"
           (equalp (third tracks)
                   '((3/5 220.0 0) (121/200 220.0 32/127) (169/200 220.0 32/127) (17/20 220.0 0)))))
  (check "short note" (equal (note-track 0 1/500 440 1)
                             '((0 440 0) (1/1000 440 1) (1/1000 440 1) (1/500 440 0))))
  (let ((first-sound (chord-seq-additive seq)))
    (check "new file each time" (not (equal first-sound (chord-seq-additive seq))))
    (format t "~A~%" (namestring first-sound))))
(check "no notes"
       (fails-p #'(lambda ()
                    (chord-seq-additive
                     (make-instance 'om::chord-seq :lmidic nil :lonset '(0) :ldur nil :lvel nil)))))
(format t "ok~%")
