;;; Checks om-ff/sources/markers.lisp outside OpenMusic.
;;; Usage: sbcl --script om_ff_markers_check.lisp MARKERS-LISP WORK-DIR
;;; WORK-DIR holds the input files written by test_om_ff_markers.py.

(defpackage "OM" (:use "COMMON-LISP"))
(defpackage "FF" (:use "COMMON-LISP"))
(in-package ff)

;;; Stand-ins for the OpenMusic sound class and the kernel.lisp helpers.
(defclass sound () ((path :initarg :path :reader path)
                    (om::markers :initarg :markers :initform nil)))
(defvar *work-dir* (third sb-ext:*posix-argv*))
(defun sound-file-path (sound) (pathname (path sound)))
(defun load-wav-sound (path) (make-instance 'sound :path path))
(defun tmp-output-path (source suffix type)
  (pathname (format nil "~Aout/~A-~A.~A" *work-dir* (pathname-name source) suffix type)))

(load (second sb-ext:*posix-argv*))

(defun input (name &optional markers)
  (make-instance 'sound :path (format nil "~A~A.wav" *work-dir* name) :markers markers))
(defun markers (sound) (slot-value sound 'om::markers))
(defun data (sound) (wav-data (read-wav-file (path sound))))
(defun frames (sound) (wav-frames (read-wav-file (path sound))))
(defun check (label ok)
  (unless ok
    (format t "FAILED: ~A~%" label)
    (sb-ext:exit :code 1)))
(defun fails-p (function)
  (handler-case (progn (funcall function) nil) (error () t)))

(ensure-directories-exist (format nil "~Aout/" *work-dir*))

(dolist (name '("mono16" "stereo24" "extra-chunks"))
  ;; Unsorted, repeated, and out-of-range markers.
  (let* ((given (list 0.5 0.1 0.1 0 1.0 7))
         (sound (input name given))
         (pieces (split-sound-at-markers sound))
         (joined (join-sounds-with-markers pieces)))
    (check "piece lengths" (equal (mapcar #'frames pieces) '(800 3200 4000)))
    (check "input markers unchanged" (equal (markers sound) '(0.5 0.1 0.1 0 1.0 7)))
    (check "samples unchanged" (equalp (data sound) (data joined)))
    (check "join markers" (equal (markers joined) '(0.1d0 0.5d0)))
    (check "split inverts join"
           (every #'equalp (mapcar #'data pieces)
                  (mapcar #'data (split-sound-at-markers joined))))
    (check "new files each time"
           (null (intersection (mapcar #'path pieces)
                               (mapcar #'path (split-sound-at-markers sound))
                               :test #'equal)))))

;; Placed sounds. Constant sounds make the expected samples easy to state.
(defun samples (sound)
  "Return (value count) runs of the 16-bit mono samples of SOUND."
  (let ((data (data sound)) runs)
    (loop for index from 0 below (length data) by 2
          for raw = (little-endian data index 2)
          for value = (if (>= raw 32768) (- raw 65536) raw)
          do (if (eql value (first (first runs)))
                 (incf (second (first runs)))
               (push (list value 1) runs)))
    (nreverse runs)))
(defun placed (names positions)
  (join-sounds-with-markers (mapcar #'input names) positions))

;; low is 1000, high is 30000, negative is -30000; each lasts 100 ms (800 frames).
(let ((sound (placed '("low" "high") '(50 200.0))))
  (check "gaps" (equal (samples sound) '((0 400) (1000 800) (0 400) (30000 800))))
  (check "ms markers" (equal (markers sound) '(0.05d0 0.2d0))))
(let ((sound (placed '("low" "high") '(0 50))))
  (check "overlap" (equal (samples sound) '((1000 400) (31000 400) (30000 400))))
  (check "no marker at 0" (equal (markers sound) '(0.05d0))))
(check "limited" (equal (samples (placed '("high" "high") '(0 0))) '((32767 800))))
(check "limited below"
       (equal (samples (placed '("negative" "negative") '(0 0))) '((-32768 800))))
(check "short sound inside a long one"
       (equal (samples (placed '("low" "low" "high") '(0 100 50)))
              '((1000 400) (31000 800) (1000 400))))
(check "times out of order"
       (equal (samples (placed '("high" "low") '(100 0))) '((1000 800) (30000 800))))
(check "8-bit" (equal (coerce (data (placed '("byte" "byte") '(0 200))) 'list)
                      (append (make-list 800 :initial-element 138)
                              (make-list 800 :initial-element 128)
                              (make-list 800 :initial-element 138))))
(check "8-bit overlap" (every #'(lambda (value) (= value 148))
                              (data (placed '("byte" "byte") '(0 0)))))

;; Positions from a sound: 0 is added when absent and not repeated.
(dolist (given '((0.2 0.1) (0 0.1 0.2)))
  (let ((sound (placed '("low" "high" "low") (input "mono16" given))))
    (check "sound markers"
           (and (equal (samples sound) '((1000 800) (30000 800) (1000 800)))
                (equal (markers sound) '(0.1d0 0.2d0))))))
(dolist (name '("mono16" "stereo24"))
  (let ((sound (input name '(0.1 0.5))))
    (check "split pieces return to their markers"
           (equalp (data sound)
                   (data (join-sounds-with-markers (split-sound-at-markers sound) sound))))))
(check "extra positions" (= 800 (frames (placed '("low") '(0 500)))))
(check "too few positions" (fails-p #'(lambda () (placed '("low" "low") '(0)))))
(check "negative time" (fails-p #'(lambda () (placed '("low") '(-1)))))
(check "bad positions" (fails-p #'(lambda () (placed '("low") 100))))

(check "no markers gives one piece"
       (= 1 (length (split-sound-at-markers (input "mono16")))))
(check "one sound has no markers"
       (null (markers (join-sounds-with-markers (list (input "mono16"))))))
(check "empty list" (fails-p #'(lambda () (join-sounds-with-markers nil))))
(check "mixed formats"
       (fails-p #'(lambda ()
                    (join-sounds-with-markers (list (input "mono16") (input "stereo24"))))))
(check "not a wav" (fails-p #'(lambda () (split-sound-at-markers (input "not-wav")))))
(format t "ok~%")
