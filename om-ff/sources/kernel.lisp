;;;===================================================
;;; om-ff kernel
;;; Locate and run the bundled fortissimo executable.
;;;===================================================

(in-package ff)

(defvar *library-directory* nil)

(defun kernel-version ()
  "Run the bundled kernel with --version and return the trimmed stdout."
  (trim-output (run-kernel (kernel-path) "--version")))

(defun kernel-path ()
  "Return the pathname of the bundled Mac fortissimo kernel."
  (om::om-make-pathname
   :directory (append (pathname-directory (library-directory))
                      '("resources" "bin" "mac" "fortissimo"))
   :host (pathname-host (library-directory))
   :device (pathname-device (library-directory))
   :name "fortissimo"))

(defun library-directory ()
  "Return the om-ff library folder."
  (or *library-directory*
      (registered-library-directory)
      (error "om-ff library folder is unknown")))

(defun registered-library-directory ()
  (let ((lib (om::find-library "om-ff")))
    (when lib
      (make-pathname :host (pathname-host (om::lib-pathname lib))
                     :device (pathname-device (om::lib-pathname lib))
                     :directory (pathname-directory (om::lib-pathname lib))))))

(defun run-kernel (path &rest args)
  "Run the kernel and return its stdout as a string."
  (unless (and path (probe-file path))
    (error "fortissimo kernel not found: ~A"
           (if path (namestring path) "resources/bin/mac/fortissimo/fortissimo")))
  (run-shell (format nil "~s~{ ~a~}" (namestring path) args)))

(defun run-shell (cmd)
  "Run a shell command and return its stdout as a string."
  (let ((out (make-string-output-stream)))
    (sys:call-system-showing-output cmd
                                    :wait t
                                    :output-stream out
                                    :show-cmd nil)
    (get-output-stream-string out)))

(defun trim-output (text)
  (string-trim '(#\Space #\Tab #\Newline #\Return) text))
