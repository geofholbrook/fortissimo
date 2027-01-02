;;; Checks the tracks transforms in om-ff/sources/kernel.lisp outside OpenMusic.
;;; Usage: sbcl --script om_ff_tracks_check.lisp KERNEL-LISP WORK-DIR PYTHON

(defpackage "OM" (:use "COMMON-LISP"))
(defpackage "LISPWORKS" (:export "ENVIRONMENT-VARIABLE"))
(defpackage "HCL" (:export "GET-WORKING-DIRECTORY"))
(unless (find-package "SYS") (defpackage "SYS"))
(sb-ext:without-package-locks
  (export (intern "CALL-SYSTEM-SHOWING-OUTPUT" "SYS") "SYS"))
(defpackage "FF" (:use "COMMON-LISP"))
(in-package ff)

(defclass sound () ())
(defvar *work-dir* (third sb-ext:*posix-argv*))
(handler-bind ((warning #'muffle-warning))
  (load (second sb-ext:*posix-argv*))
  ;; Replace the parts that need OpenMusic or the development server.
  (defun tmp-directory () (pathname (format nil "~Aout/" *work-dir*)))
  (defun run-ff (args)
    (let ((process (sb-ext:run-program (fourth sb-ext:*posix-argv*)
                                       (list* "-m" "fortissimo" args))))
      (unless (= 0 (sb-ext:process-exit-code process))
        (error "fortissimo failed")))))

(defun check (label ok)
  (unless ok
    (format t "FAILED: ~A~%" label)
    (sb-ext:exit :code 1)))
(defun fails-p (function)
  (handler-case (progn (funcall function) nil) (error () t)))

(ensure-directories-exist (tmp-directory))
(let* ((source (format nil "~Atracks.txt" *work-dir*))
       (longer (file-transform source 2 "stretch" "--factor"))
       (other (file-transform source 3 "stretch" "--factor"))
       (higher (file-transform longer '((0 1) (4 2)) "shift" "--ratio"))
       (softer (file-transform higher 0.5 "gain" "--factor")))
  (check "new file each time" (not (equal longer other)))
  (check "bad curve" (fails-p #'(lambda () (file-transform source "x" "gain" "--factor"))))
  (check "no source" (fails-p #'(lambda () (file-transform nil 2 "gain" "--factor"))))
  (check "not a tracks file"
         (fails-p #'(lambda () (file-transform (second sb-ext:*posix-argv*) 2 "gain" "--factor"))))
  (format t "~A~%ok~%" (namestring softer)))
