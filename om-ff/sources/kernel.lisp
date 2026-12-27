;;;===================================================
;;; om-ff kernel
;;; Locate and run the bundled fortissimo executable.
;;;===================================================

(in-package ff)

(defvar *library-directory* nil)

(defun kernel-version ()
  "Return the kernel version from the dev server or the bundled executable."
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

(defun tmp-directory ()
  "Return the om-ff temporary folder in the current workspace."
  (unless om::*om-tmpfiles-folder*
    (error "om-ff needs an OpenMusic workspace with a tmp files folder"))
  (om::check-folder (om::tmpfile nil :subdirs '("om-ff"))))

(defun tmp-omi-path (sound-path &optional (suffix "notes"))
  "Return a workspace tmp pathname for an analysis .omi file."
  (let ((dir (tmp-directory))
        (name (or (pathname-name sound-path) "sound")))
    (make-pathname :directory (pathname-directory dir)
                   :host (pathname-host dir)
                   :device (pathname-device dir)
                   :name (format nil "~A-~A" name suffix)
                   :type "omi")))

(defun sound-file-path (sound)
  "Return the disk pathname of an OM sound object."
  (let ((path (om::om-sound-file-name sound)))
    (unless (and path (probe-file path))
      (error "sound has no file on disk"))
    path))

(defun sound-notes (sound &optional (amp-threshold -40))
  "Run fortissimo notes on SOUND and return the loaded chord-seq.

Uses the dev server when it is running, otherwise the bundled executable."
  (let* ((sound-path (sound-file-path sound))
         (output-path (tmp-omi-path sound-path))
         (stdout (run-kernel (kernel-path)
                             "notes"
                             (namestring sound-path)
                             "--amp-threshold"
                             (princ-to-string amp-threshold)
                             "-o"
                             (namestring output-path))))
    (unless (probe-file output-path)
      (error "fortissimo notes did not write ~A~%~A"
             (namestring output-path)
             stdout))
    (load-chord-seq output-path)))

(defun sound-spectrum (sound &optional (amp-threshold -40))
  "Run fortissimo spectrum on SOUND and return the loaded chord.

Uses the dev server when it is running, otherwise the bundled executable."
  (let* ((sound-path (sound-file-path sound))
         (output-path (tmp-omi-path sound-path "spectrum"))
         (stdout (run-kernel (kernel-path)
                             "spectrum"
                             (namestring sound-path)
                             "--format"
                             "om-chord"
                             "--amp-threshold"
                             (princ-to-string amp-threshold)
                             "-o"
                             (namestring output-path))))
    (unless (probe-file output-path)
      (error "fortissimo spectrum did not write ~A~%~A"
             (namestring output-path)
             stdout))
    (load-chord output-path)))

(defun load-chord (path)
  "Read an OpenMusic .omi file and return the chord instance."
  (unless (probe-file path)
    (error "chord file not found: ~A" (namestring path)))
  (setf om::*instance-to-load* nil)
  (om::eval-non-text-file path)
  (let* ((loaded om::*instance-to-load*)
         (chord (chord-from-loaded loaded)))
    (setf om::*instance-to-load* nil)
    (unless chord
      (error "could not read a chord from ~A" (namestring path)))
    chord))

(defun chord-from-loaded (loaded)
  (cond
    ((typep loaded 'om::chord) loaded)
    ((and loaded
          (ignore-errors (om::instance loaded))
          (typep (om::instance loaded) 'om::chord))
     (om::instance loaded))
    (t nil)))

(defun load-chord-seq (path)
  "Read an OpenMusic .omi file and return the chord-seq instance."
  (unless (probe-file path)
    (error "chord-seq file not found: ~A" (namestring path)))
  (setf om::*instance-to-load* nil)
  (om::eval-non-text-file path)
  (let* ((loaded om::*instance-to-load*)
         (chord-seq (chord-seq-from-loaded loaded)))
    (setf om::*instance-to-load* nil)
    (unless chord-seq
      (error "could not read a chord-seq from ~A" (namestring path)))
    chord-seq))

(defun chord-seq-from-loaded (loaded)
  (cond
    ((typep loaded 'om::chord-seq) loaded)
    ((and loaded
          (ignore-errors (om::instance loaded))
          (typep (om::instance loaded) 'om::chord-seq))
     (om::instance loaded))
    (t nil)))

(defun ping-dev-server ()
  "POST --version to the development server and return the printed version."
  (trim-output (run-on-dev-server (list "--version"))))

(defun run-kernel (path &rest args)
  "Run ARGS on the dev server, or on the bundled executable when it is down."
  (if (dev-server-running-p)
      (run-on-dev-server args)
    (run-kernel-executable path args)))

(defun run-kernel-executable (path args)
  "Run the bundled kernel and return its stdout as a string."
  (unless (and path (probe-file path))
    (error "fortissimo kernel not found: ~A"
           (if path (namestring path) "resources/bin/mac/fortissimo/fortissimo")))
  (run-shell (format nil "~{~a~^ ~}" (mapcar #'shell-quote (cons path args)))))

(defun dev-server-running-p ()
  "True when the fortissimo dev server answers /health."
  (let ((status (trim-output
                 (run-shell
                  (format nil "curl -sf --max-time 0.2 ~a >/dev/null 2>&1 ; echo $?"
                          (shell-quote (format nil "~a/health" (dev-server-base-url))))))))
    (string= status "0")))

(defun run-on-dev-server (args)
  "POST ARGS to the dev server and return stdout."
  (let ((request (dev-server-temp-path "request"))
        (response (dev-server-temp-path "response")))
    (unwind-protect
        (progn
          (write-dev-request request args)
          (unless (dev-server-post request response)
            (error "fortissimo dev server request failed"))
          (read-dev-stdout response))
      (ignore-errors (delete-file request))
      (ignore-errors (delete-file response)))))

(defun dev-server-base-url ()
  "Return the dev server URL with no trailing slash."
  (let ((from-env (ignore-errors (lispworks:environment-variable "FORTISSIMO_DEV_URL"))))
    (string-right-trim "/"
                       (or (and (stringp from-env)
                                (not (string= from-env ""))
                                from-env)
                           "http://127.0.0.1:8766"))))

(defun dev-server-temp-path (role)
  (format nil "/tmp/om-ff-dev-~A-~A-~A.sexp"
          role
          (get-universal-time)
          (random 1000000)))

(defun write-dev-request (path args)
  (with-open-file (stream path
                          :direction :output
                          :if-exists :supersede
                          :if-does-not-exist :create
                          :external-format :utf-8)
    (let ((*print-pretty* nil)
          (*print-length* nil)
          (*print-level* nil)
          (*print-escape* t))
      (prin1 (list :cwd (dev-server-cwd) :argv args) stream)
      (terpri stream))))

(defun dev-server-post (request response)
  "POST REQUEST to /run, write the body to RESPONSE, and return success."
  (let ((status (trim-output
                 (run-shell
                  (format nil
                          "curl -sf --max-time 3600 -o ~a -X POST -H ~a --data-binary @~a ~a >/dev/null 2>&1 ; echo $?"
                          (shell-quote response)
                          (shell-quote "Content-Type: text/plain; charset=utf-8")
                          (shell-quote request)
                          (shell-quote (format nil "~a/run" (dev-server-base-url))))))))
    (string= status "0")))

(defun read-dev-stdout (path)
  (with-open-file (stream path :direction :input)
    (let ((stdout (getf (read stream) :stdout)))
      (unless (stringp stdout)
        (error "fortissimo dev server returned an unexpected response"))
      stdout)))

(defun dev-server-cwd ()
  (namestring (hcl:get-working-directory)))

(defun shell-quote (value)
  (format nil "~s" (if (pathnamep value) (namestring value) value)))

(defun run-shell (cmd)
  "Run a shell command and return its stdout as a string."
  (let ((out (make-string-output-stream)))
    (sys:call-system-showing-output cmd
                                    :wait t
                                    :output-stream out
                                    :show-cmd nil
                                    :prefix "")
    (get-output-stream-string out)))

(defun trim-output (text)
  (string-trim '(#\Space #\Tab #\Newline #\Return) text))
