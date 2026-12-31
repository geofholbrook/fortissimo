;;;===================================================
;;; om-ff markers
;;; Split a sound at its markers, and join sounds into one with markers.
;;;
;;; The development server does the audio work. Markers belong to the
;;; OpenMusic sound and not to its file, so they are read and set here.
;;;===================================================

(in-package ff)

(defun split-sound-at-markers (sound)
  "Cut SOUND at each marker and return the pieces as a list of sounds."
  (let* ((source-path (sound-file-path sound))
         (suffix (unused-suffix source-path "split"))
         (stdout (run-ff (list "split" (namestring source-path)
                               "--times" (times-argument (sound-marker-times sound))
                               "-o" (namestring (tmp-output-path source-path suffix "wav"))))))
    (loop for index from 1 to (first (printed-integers stdout "pieces:"))
          collect (sound-from-kernel (numbered-output-path source-path suffix index)
                                     stdout
                                     "split"))))

(defun join-sounds-with-markers (sounds &optional positions)
  "Join SOUNDS into one sound with a marker where each sound begins.

POSITIONS is NIL to place the sounds end to end, a list of times in
milliseconds, or a sound whose markers are used."
  (unless (and sounds (listp sounds))
    (error "join-sounds needs a list of sounds"))
  (let* ((source-paths (mapcar #'sound-file-path sounds))
         (first-path (first source-paths))
         (times (join-times positions (length sounds)))
         (output-path (numbered-output-path first-path (unused-suffix first-path "join") 1))
         (stdout (run-ff (append (list "join")
                                 (mapcar #'namestring source-paths)
                                 (list "-o" (namestring output-path))
                                 (when times
                                   (list "--times" (times-argument times))))))
         (sound (sound-from-kernel output-path stdout "join")))
    (setf (slot-value sound 'om::markers)
          (onset-markers (printed-integers stdout "onsets:")
                         (first (printed-integers stdout "sample_rate:"))))
    sound))

(defun join-times (positions count)
  "Return COUNT start times in ms, or NIL to join end to end."
  (let ((times (cond ((null positions) nil)
                     ((typep positions 'sound) (sound-marker-times positions))
                     ((listp positions) positions)
                     (t (error "markers must be a list of times in ms, or a sound")))))
    (when times
      (when (< (length times) count)
        (error "join-sounds has ~D sound~:P but only ~D position~:P to place them at"
               count (length times)))
      (subseq times 0 count))))

(defun sound-marker-times (sound)
  "Return the markers of SOUND in ms and in time order, always starting at 0."
  (let ((times (mapcar #'(lambda (time) (* 1000 (rational time)))
                       (slot-value sound 'om::markers))))
    (sort (remove-duplicates (cons 0 (remove-if #'minusp times))) #'<)))

(defun onset-markers (onsets rate)
  "Return ONSETS in seconds, in time order. The start of the file gets no marker.

Double floats keep the times exact to the sample in long files."
  (mapcar #'(lambda (frame) (/ frame (float rate 1d0)))
          (sort (remove-duplicates (remove 0 onsets)) #'<)))

(defun times-argument (times)
  "Print TIMES in ms for a --times flag."
  (format nil "~{~A~^,~}" (mapcar #'time-string times)))

(defun time-string (time)
  "Print TIME in ms as a plain decimal, exact to a nanosecond."
  (unless (and (realp time) (>= time 0))
    (error "expected a time in ms, 0 or later, but got ~S" time))
  (multiple-value-bind (whole millionths) (floor (round (* (rational time) 1000000)) 1000000)
    (format nil "~D.~6,'0D" whole millionths)))

(defun printed-integers (stdout key)
  "Return the integers printed after KEY on its line of STDOUT."
  (let ((start (search key stdout)))
    (unless start
      (error "fortissimo did not print ~A~%~A" key stdout))
    (let ((end (or (position #\Newline stdout :start start) (length stdout))))
      (with-input-from-string (stream stdout :start (+ start (length key)) :end end)
        (loop for value = (read stream nil nil)
              while value
              collect value)))))

(defun unused-suffix (source-path kind)
  "Return a suffix such as split-1 that no earlier result uses.

Sounds from an earlier evaluation still read their files, so those files
must not be overwritten."
  (loop for run from 1
        for suffix = (format nil "~A-~D" kind run)
        unless (probe-file (numbered-output-path source-path suffix 1))
        return suffix))

(defun numbered-output-path (source-path suffix index)
  "Return the pathname that fortissimo split gives to piece INDEX."
  (tmp-output-path source-path (format nil "~A-~3,'0D" suffix index) "wav"))
