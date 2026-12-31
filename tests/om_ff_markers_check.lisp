;;; Checks om-ff/sources/markers.lisp outside OpenMusic.
;;; Usage: sbcl --script om_ff_markers_check.lisp MARKERS-LISP WORK-DIR PYTHON
;;; WORK-DIR holds the input files written by test_om_ff_markers.py.
;;; Cutting and mixing are tested in test_splice.py.

(defpackage "OM" (:use "COMMON-LISP"))
(defpackage "FF" (:use "COMMON-LISP"))
(in-package ff)

;;; Stand-ins for the OpenMusic sound class and the kernel.lisp helpers.
(defclass sound () ((path :initarg :path :reader path)
                    (om::markers :initarg :markers :initform nil)))
(defvar *work-dir* (third sb-ext:*posix-argv*))
(defun sound-file-path (sound) (pathname (path sound)))
(defun tmp-output-path (source suffix type)
  (pathname (format nil "~Aout/~A-~A.~A" *work-dir* (pathname-name source) suffix type)))
(defun run-ff (args)
  "Run fortissimo directly instead of through the development server."
  (let* ((stdout (make-string-output-stream))
         (process (sb-ext:run-program (fourth sb-ext:*posix-argv*)
                                      (list* "-m" "fortissimo" args)
                                      :output stdout)))
    (unless (= 0 (sb-ext:process-exit-code process))
      (error "fortissimo failed"))
    (get-output-stream-string stdout)))
(defun sound-from-kernel (path stdout command)
  (declare (ignore stdout command))
  (make-instance 'sound :path (or (probe-file path) (error "no file ~A" path))))

(load (second sb-ext:*posix-argv*))

(defun input (&optional markers)
  "Return the input sound: 1 s of stereo 24-bit noise at 8000 Hz."
  (make-instance 'sound :path (format nil "~Anoise.wav" *work-dir*) :markers markers))
(defun markers (sound) (slot-value sound 'om::markers))
(defun bytes (sound)
  (with-open-file (stream (path sound) :element-type '(unsigned-byte 8))
    (let ((bytes (make-array (file-length stream) :element-type '(unsigned-byte 8))))
      (read-sequence bytes stream)
      bytes)))
(defun frames (sound) (/ (- (length (bytes sound)) 44) 6))
(defun check (label ok)
  (unless ok
    (format t "FAILED: ~A~%" label)
    (sb-ext:exit :code 1)))
(defun fails-p (function)
  (handler-case (progn (funcall function) nil) (error () t)))

(ensure-directories-exist (format nil "~Aout/" *work-dir*))

;; Unsorted, repeated, and out-of-range markers.
(let* ((given (list 0.5 0.1 0.1 0 1.0 7))
       (sound (input given))
       (pieces (split-sound-at-markers sound))
       (joined (join-sounds-with-markers pieces)))
  (check "piece lengths" (equal (mapcar #'frames pieces) '(800 3200 4000)))
  (check "input markers unchanged" (equal (markers sound) '(0.5 0.1 0.1 0 1.0 7)))
  (check "join inverts split" (equalp (bytes sound) (bytes joined)))
  (check "join markers" (equal (markers joined) '(0.1d0 0.5d0)))
  (check "pieces return to their markers"
         (equalp (bytes sound) (bytes (join-sounds-with-markers pieces sound))))
  (let ((again (split-sound-at-markers joined)))
    (check "split inverts join"
           (every #'equalp (mapcar #'bytes pieces) (mapcar #'bytes again))))
  (check "new files each time"
         (null (intersection (mapcar #'path pieces)
                             (mapcar #'path (split-sound-at-markers sound))
                             :test #'equal))))

(check "no markers gives one piece"
       (equal (mapcar #'frames (split-sound-at-markers (input))) '(8000)))

(let ((sound (join-sounds-with-markers (list (input) (input)) '(50 200.5))))
  (check "ms positions" (= (frames sound) (+ 1604 8000)))
  (check "ms markers" (equal (markers sound) '(0.05d0 0.2005d0))))
;; Positions from a sound: 0 is added when absent and not repeated.
(dolist (given '((0.2 0.1) (0 0.1 0.2)))
  (check "positions from a sound"
         (equal (join-times (input given) 3)
                (list 0 (* 1000 (rational 0.1)) (* 1000 (rational 0.2))))))
(check "extra positions" (equal (join-times '(0 500) 1) '(0)))
(check "too few positions" (fails-p #'(lambda () (join-times '(0) 2))))
(check "bad positions" (fails-p #'(lambda () (join-times 100 1))))
(check "negative time" (fails-p #'(lambda () (time-string -1))))
(check "empty list" (fails-p #'(lambda () (join-sounds-with-markers nil))))
(check "times argument"
       (equal (times-argument '(0 1000 1/3 2.5d0)) "0.000000,1000.000000,0.333333,2.500000"))
(format t "ok~%")
