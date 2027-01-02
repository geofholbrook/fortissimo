;;;===================================================
;;; om-ff kernel
;;; Run fortissimo commands on the development server.
;;;===================================================

(in-package ff)

(defun kernel-version ()
  "Return the kernel version from the development server."
  (trim-output (run-kernel "--version")))

(defun tmp-directory ()
  "Return the om-ff temporary folder in the current workspace."
  (unless om::*om-tmpfiles-folder*
    (error "om-ff needs an OpenMusic workspace with a tmp files folder"))
  (om::check-folder (om::tmpfile nil :subdirs '("om-ff"))))

(defun tmp-output-path (source-path suffix type)
  "Return a workspace tmp pathname named from SOURCE-PATH, SUFFIX, and TYPE."
  (let ((dir (tmp-directory))
        (name (or (pathname-name source-path) "sound")))
    (make-pathname :directory (pathname-directory dir)
                   :host (pathname-host dir)
                   :device (pathname-device dir)
                   :name (format nil "~A-~A" name suffix)
                   :type type)))

(defun tmp-omi-path (sound-path)
  "Return a workspace tmp pathname for an analysis .omi file."
  (tmp-output-path sound-path "notes" "omi"))

(defun sound-file-path (sound)
  "Return the disk pathname of an OM sound object."
  (let ((path (om::om-sound-file-name sound)))
    (unless (and path (probe-file path))
      (error "sound has no file on disk"))
    path))

(defun input-file-path (file)
  "Return an existing pathname from a pathname or namestring."
  (let ((path (cond
                ((pathnamep file) file)
                ((stringp file) (pathname file))
                (t (error "expected a file path")))))
    (unless (probe-file path)
      (error "file not found: ~A" (namestring path)))
    path))

(defun sound-info (sound)
  "Run fortissimo info on SOUND and return (sample-rate samples duration peak)."
  (parse-info (run-ff (list "info" (namestring (sound-file-path sound))))))

(defun sound-analyze (sound &optional fft-size hop)
  "Run fortissimo analyze on SOUND and return the .npz pathname."
  (let* ((sound-path (sound-file-path sound))
         (output-path (tmp-output-path sound-path "analyze" "npz")))
    (require-output
     output-path
     (run-ff (append (list "analyze" (namestring sound-path)
                           "-o" (namestring output-path))
                     (optional-flag "--fft-size" fft-size)
                     (optional-flag "--hop" hop)))
     "analyze")))

(defun sound-analyze-group-delay (sound &optional fft-size hop)
  "Run fortissimo analyze-group-delay on SOUND and return the .npz pathname."
  (let* ((sound-path (sound-file-path sound))
         (output-path (tmp-output-path sound-path "group-delay" "npz")))
    (require-output
     output-path
     (run-ff (append (list "analyze-group-delay" (namestring sound-path)
                           "-o" (namestring output-path))
                     (optional-flag "--fft-size" fft-size)
                     (optional-flag "--hop" hop)))
     "analyze-group-delay")))

(defun source-transients (source)
  "Run fortissimo transients on a sound or group-delay analysis and return (time strength) pairs."
  (let* ((input-path (transient-source-path source))
         (output-path (tmp-output-path input-path "transients" "txt")))
    (require-output
     output-path
     (run-ff (list "transients" (namestring input-path)
                   "-o" (namestring output-path)))
     "transients")
    (load-transient-pairs output-path)))

(defun select-transient-pairs (pairs keep-ratio)
  "Keep the strongest KEEP-RATIO fraction of PAIRS and return them in time order."
  (let* ((ratio (if keep-ratio keep-ratio 0.5))
         (markers (normalize-transient-pairs pairs))
         (count (length markers)))
    (unless (and (numberp ratio) (<= 0 ratio 1))
      (error "keep-ratio must be between 0 and 1"))
    (cond
      ((or (= ratio 0) (= count 0)) nil)
      ((= ratio 1) (sort-transient-pairs markers))
      (t
       (let* ((keep-count (round (* ratio count)))
              (strongest (subseq (sort (copy-list markers) #'> :key #'second)
                                 0
                                 (min count keep-count))))
         (sort-transient-pairs strongest))))))

(defun normalize-transient-pairs (pairs)
  (unless (listp pairs)
    (error "transients must be a list of (time strength) pairs"))
  (mapcar #'normalize-transient-pair pairs))

(defun normalize-transient-pair (pair)
  (unless (and (listp pair) (= (length pair) 2) (numberp (first pair)) (numberp (second pair)))
    (error "expected a (time strength) pair"))
  (list (first pair) (second pair)))

(defun sort-transient-pairs (pairs)
  (sort (copy-list pairs) #'< :key #'first))

(defun transient-source-path (source)
  "Return the WAV or group-delay pathname for SOURCE."
  (if (typep source 'sound)
      (sound-file-path source)
    (input-file-path source)))

(defun file-resynth (path)
  "Run fortissimo resynth on an analysis file and return a sound."
  (let* ((input-path (input-file-path path))
         (output-path (tmp-output-path input-path "resynth" "wav")))
    (sound-from-kernel output-path
                       (run-ff (list "resynth" (namestring input-path)
                                     "-o" (namestring output-path)))
                       "resynth")))

(defun sound-stretch (sound factor)
  "Time-stretch SOUND by a constant factor or a breakpoint curve."
  (sound-transform sound factor "stretch" "--factor"))

(defun sound-shift (sound ratio)
  "Pitch-shift SOUND by a constant ratio or a breakpoint curve."
  (sound-transform sound ratio "shift" "--ratio"))

(defun sound-gain (sound factor)
  "Apply a constant or breakpoint gain envelope to SOUND."
  (sound-transform sound factor "gain" "--factor"))

(defun sound-filter (sound breakpoints)
  "Filter SOUND with a frequency/gain breakpoint curve."
  (let* ((sound-path (sound-file-path sound))
         (curve-path (tmp-output-path sound-path "filter" "txt"))
         (output-path (tmp-output-path sound-path "filter" "wav")))
    (write-breakpoints curve-path (breakpoint-pairs breakpoints))
    (sound-from-kernel output-path
                       (run-ff (list "filter" (namestring sound-path)
                                     "--breakpoints" (namestring curve-path)
                                     "-o" (namestring output-path)))
                       "filter")))

(defun sound-peaks (sound &optional threshold)
  "Run fortissimo peaks on SOUND and return the peaks text pathname."
  (let* ((sound-path (sound-file-path sound))
         (output-path (tmp-output-path sound-path "peaks" "txt")))
    (require-output
     output-path
     (run-ff (append (list "peaks" (namestring sound-path)
                           "-o" (namestring output-path))
                     (optional-flag "--threshold" threshold)))
     "peaks")))

(defun sound-notes (sound &optional (amp-threshold -40) density fa max-partials)
  "Run fortissimo notes on SOUND and return the loaded chord-seq.

Requires the development server."
  (let* ((sound-path (sound-file-path sound))
         (output-path (tmp-omi-path sound-path)))
    (require-output
     output-path
     (run-ff (append (list "notes" (namestring sound-path) "-o" (namestring output-path))
                     (optional-flag "--amp-threshold" amp-threshold)
                     (optional-flag "--density" density)
                     (optional-flag "--fa" fa)
                     (optional-flag "--max-partials" max-partials)))
     "notes")
    (load-chord-seq output-path)))

(defun sound-spectrum (sound &optional (amp-threshold -40) fa max-partials gate-db)
  "Run fortissimo spectrum on SOUND and return (frequency amplitude) pairs.

Requires the development server."
  (let* ((sound-path (sound-file-path sound))
         (output-path (tmp-output-path sound-path "spectrum" "txt")))
    (require-output
     output-path
     (run-ff (append (list "spectrum" (namestring sound-path)
                           "-o" (namestring output-path))
                     (optional-flag "--amp-threshold" amp-threshold)
                     (optional-flag "--fa" fa)
                     (optional-flag "--max-partials" max-partials)
                     (optional-flag "--gate-db" gate-db)))
     "spectrum")
    (load-spectrum output-path)))

(defun sound-modres (sound &optional amp-threshold fa max-partials iterations)
  "Run fortissimo modres on SOUND and return a list of resonance records."
  (let* ((sound-path (sound-file-path sound))
         (output-path (tmp-output-path sound-path "modres" "txt")))
    (require-output
     output-path
     (run-ff (append (list "modres" (namestring sound-path)
                           "-o" (namestring output-path))
                     (optional-flag "--amp-threshold" amp-threshold)
                     (optional-flag "--fa" fa)
                     (optional-flag "--max-partials" max-partials)
                     (optional-flag "--iterations" iterations)))
     "modres")
    (load-resonances output-path)))

(defun file-reson-synth (path &optional cutoff-db max-duration impulse)
  "Run fortissimo reson-synth on a model file and return a sound."
  (let* ((input-path (input-file-path path))
         (output-path (tmp-output-path input-path "reson-synth" "wav")))
    (sound-from-kernel
     output-path
     (run-ff (append (list "reson-synth" (namestring input-path)
                           "-o" (namestring output-path))
                     (optional-flag "--cutoff-db" cutoff-db)
                     (optional-flag "--max-duration" max-duration)
                     (optional-flag "--impulse" impulse)))
     "reson-synth")))

(defun sound-track (sound &optional fa death-db max-partials min-length)
  "Run fortissimo track on SOUND and return the tracks text pathname."
  (let* ((sound-path (sound-file-path sound))
         (output-path (tmp-output-path sound-path "track" "txt")))
    (require-output
     output-path
     (run-ff (append (list "track" (namestring sound-path)
                           "-o" (namestring output-path))
                     (optional-flag "--fa" fa)
                     (optional-flag "--death-db" death-db)
                     (optional-flag "--max-partials" max-partials)
                     (optional-flag "--min-length" min-length)))
     "track")))

(defun file-additive (path)
  "Run fortissimo additive on a tracks file and return a sound."
  (let* ((input-path (input-file-path path))
         (output-path (tmp-output-path input-path "additive" "wav")))
    (sound-from-kernel output-path
                       (run-ff (list "additive" (namestring input-path)
                                     "-o" (namestring output-path)))
                       "additive")))

(defun sound-f0 (sound)
  "Run fortissimo f0 on SOUND and return a bpf of time in seconds and Hz."
  (let* ((sound-path (sound-file-path sound))
         (output-path (tmp-output-path sound-path "f0" "txt")))
    (require-output
     output-path
     (run-ff (list "f0" (namestring sound-path) "-o" (namestring output-path)))
     "f0")
    (load-f0-bpf output-path)))

(defun sound-harmonic (sound &optional harmonics)
  "Run fortissimo harmonic on SOUND and return the tracks text pathname."
  (let* ((sound-path (sound-file-path sound))
         (output-path (tmp-output-path sound-path "harmonic" "txt")))
    (require-output
     output-path
     (run-ff (append (list "harmonic" (namestring sound-path)
                           "-o" (namestring output-path))
                     (optional-flag "--harmonics" harmonics)))
     "harmonic")))

(defun file-edit (path &optional keep-harmonics transpose stretch)
  "Run fortissimo edit on a tracks file and return a sound."
  (let* ((input-path (input-file-path path))
         (output-path (tmp-output-path input-path "edit" "wav")))
    (sound-from-kernel
     output-path
     (run-ff (append (list "edit" (namestring input-path)
                           "-o" (namestring output-path))
                     (optional-flag "--keep-harmonics" keep-harmonics)
                     (optional-flag "--transpose" transpose)
                     (optional-flag "--stretch" stretch)))
     "edit")))

(defun sound-transform (sound curve kind value-flag)
  "Run a stretch, shift, or gain transform and return a sound."
  (let* ((sound-path (sound-file-path sound))
         (output-path (tmp-output-path sound-path kind "wav"))
         (curve-args (transform-curve-args sound-path curve kind value-flag)))
    (sound-from-kernel
     output-path
     (run-ff (append (list kind (namestring sound-path) "-o" (namestring output-path))
                     curve-args))
     kind)))

(defun file-transform (path curve kind value-flag)
  "Run a stretch, shift, or gain transform on a tracks file and return a new one."
  (let* ((input-path (input-file-path path))
         (output-path (unused-tracks-path input-path kind)))
    (unless (string-equal (pathname-type input-path) "txt")
      (error "~A needs a sound or a tracks text file, but got ~A"
             kind (namestring input-path)))
    (require-output
     output-path
     (run-ff (append (list kind (namestring input-path) "-o" (namestring output-path))
                     (transform-curve-args input-path curve kind value-flag)))
     kind)))

(defun unused-tracks-path (source-path kind)
  "Return a new tracks pathname, so that two boxes never share one file."
  (loop for run from 1
        for path = (tmp-output-path source-path (format nil "~A-~D" kind run) "txt")
        unless (probe-file path)
        return path))

(defun transform-curve-args (sound-path curve kind value-flag)
  "Return CLI args for a constant transform value or a breakpoint file."
  (cond
    ((numberp curve)
     (list value-flag (princ-to-string curve)))
    ((or (breakpoint-curve-p curve) (breakpoint-list-p curve))
     (let ((curve-path (tmp-output-path sound-path kind "txt")))
       (write-breakpoints curve-path (breakpoint-pairs curve))
       (list "--breakpoints" (namestring curve-path))))
    (t
     (error "~A needs a number, bpf, or list of pairs" kind))))

(defun breakpoint-curve-p (curve)
  (and curve (ignore-errors (om::bpf-p curve))))

(defun breakpoint-list-p (curve)
  (and (listp curve) curve (every #'breakpoint-pair-p curve)))

(defun breakpoint-pair-p (pair)
  (and (listp pair)
       (= (length pair) 2)
       (numberp (first pair))
       (numberp (second pair))))

(defun breakpoint-pairs (curve)
  "Return a list of (x y) pairs from a bpf or a list of pairs."
  (cond
    ((breakpoint-curve-p curve)
     (mapcar #'list (om::x-points curve) (om::y-points curve)))
    ((breakpoint-list-p curve) curve)
    (t (error "expected a bpf or a list of pairs"))))

(defun write-breakpoints (path pairs)
  "Write breakpoint pairs to PATH as space-separated text."
  (unless pairs
    (error "breakpoint curve is empty"))
  (with-open-file (stream path
                          :direction :output
                          :if-exists :supersede
                          :if-does-not-exist :create)
    (dolist (pair pairs)
      (format stream "~A ~A~%" (first pair) (second pair))))
  path)

(defun optional-flag (flag value)
  "Return (FLAG printed-value) when VALUE is non-nil."
  (when value
    (list flag (princ-to-string value))))

(defun run-ff (args)
  "Run fortissimo ARGS on the development server."
  (apply #'run-kernel args))

(defun require-output (path stdout command)
  "Signal an error unless PATH exists after COMMAND."
  (unless (probe-file path)
    (error "fortissimo ~A did not write ~A~%~A"
           command
           (namestring path)
           stdout))
  path)

(defun sound-from-kernel (path stdout command)
  "Load PATH as a sound after COMMAND wrote it."
  (require-output path stdout command)
  (load-wav-sound path))

(defun load-wav-sound (path)
  "Load a WAV file from disk as an OM sound."
  (unless (probe-file path)
    (error "sound file not found: ~A" (namestring path)))
  (om::load-sound path))

(defun parse-info (stdout)
  "Parse fortissimo info stdout into (sample-rate samples duration peak)."
  (list (info-number stdout "sample_rate:")
        (info-number stdout "samples:")
        (info-number stdout "duration:")
        (info-number stdout "peak:")))

(defun info-number (stdout key)
  "Return the number that follows KEY in STDOUT."
  (let ((start (search key stdout)))
    (unless start
      (error "fortissimo info did not print ~A~%~A" key stdout))
    (with-input-from-string (stream stdout :start (+ start (length key)))
      (let ((value (read stream nil nil)))
        (unless (numberp value)
          (error "fortissimo info printed a non-number after ~A~%~A" key stdout))
        value))))

(defun load-transient-pairs (path)
  "Read a fortissimo transients text file and return (time strength) pairs."
  (unless (probe-file path)
    (error "transients file not found: ~A" (namestring path)))
  (let (pairs)
    (with-open-file (stream path :direction :input)
      (loop for line = (read-line stream nil)
            while line
            do (let ((pair (parse-transient-line line)))
                 (when pair
                   (push pair pairs)))))
    (nreverse pairs)))

(defun parse-transient-line (line)
  "Return (time strength) from a data line, or NIL for comments and blanks."
  (let ((text (string-trim '(#\Space #\Tab #\Return) line)))
    (when (and (> (length text) 0) (char/= (char text 0) #\#))
      (with-input-from-string (stream text)
        (let ((time (read stream nil nil))
              (strength (read stream nil nil)))
          (unless (and (numberp time) (numberp strength))
            (error "bad transients line: ~A" line))
          (list time strength))))))

(defun load-f0-bpf (path)
  "Read a fortissimo f0 text file and return a bpf."
  (unless (probe-file path)
    (error "f0 file not found: ~A" (namestring path)))
  (let (times values)
    (with-open-file (stream path :direction :input)
      (loop for line = (read-line stream nil)
            while line
            do (let ((pair (parse-f0-line line)))
                 (when pair
                   (push (first pair) times)
                   (push (second pair) values)))))
    (unless times
      (error "f0 file has no frames: ~A" (namestring path)))
    (om::simple-bpf-from-list (nreverse times) (nreverse values) 'om::bpf 3)))

(defun parse-f0-line (line)
  "Return (time f0) from a data line, or NIL for comments and blanks."
  (let ((text (string-trim '(#\Space #\Tab #\Return) line)))
    (when (and (> (length text) 0) (char/= (char text 0) #\#))
      (with-input-from-string (stream text)
        (let ((time (read stream nil nil))
              (value (read stream nil nil)))
          (unless (and (numberp time) (numberp value))
            (error "bad f0 line: ~A" line))
          (list time value))))))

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
  (trim-output (run-kernel "--version")))

(defun run-kernel (&rest args)
  "Run ARGS on the development server. Signal an error when it is down."
  (unless (dev-server-running-p)
    (error "the server is not running"))
  (run-on-dev-server args))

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
    (let* ((response (read stream))
           (code (getf response :code))
           (stdout (getf response :stdout)))
      (unless (eql code 0)
        (error "fortissimo failed~%~A" (trim-output (or (getf response :stderr) ""))))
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
