;;;===================================================
;;; om-ff additive
;;; Write scores as tracks files for additive synthesis.
;;;
;;; A track is one sine: a list of (time frequency amplitude) points in
;;; seconds, Hz, and linear amplitude, where 1 is full scale.
;;;===================================================

(in-package ff)

(defvar *note-fade* 5/1000
  "Length in seconds of the fades that prevent clicks at the ends of a note.")

(defun chord-seq-additive (chord-seq)
  "Run fortissimo additive on the notes of CHORD-SEQ and return a sound.

A chord-seq has no sample rate, so the OpenMusic audio preference is used."
  (let* ((tracks (chord-seq-tracks chord-seq))
         (name #P"chord-seq")
         (suffix (unused-suffix name "additive"))
         (tracks-path (tmp-output-path name suffix "txt"))
         (output-path (numbered-output-path name suffix 1)))
    (unless tracks
      (error "the chord-seq has no notes"))
    (write-tracks tracks-path tracks om::*audio-sr*)
    (sound-from-kernel output-path
                       (run-ff (list "additive" (namestring tracks-path)
                                     "-o" (namestring output-path)))
                       "additive")))

(defun chord-seq-tracks (chord-seq)
  "Return one track for each note. Amplitude is velocity / 127."
  (loop for onset in (om::lonset chord-seq)
        for midics in (om::lmidic chord-seq)
        for durations in (om::ldur chord-seq)
        for velocities in (om::lvel chord-seq)
        for offsets in (om::loffset chord-seq)
        append (loop for midic in midics
                     for duration in durations
                     for velocity in velocities
                     for offset in offsets
                     collect (note-track (/ (+ onset offset) 1000)
                                         (/ duration 1000)
                                         (om::mc->f midic)
                                         (/ velocity 127)))))

(defun note-track (onset duration frequency amplitude)
  "Return a track with constant FREQUENCY and short fades inside DURATION."
  (let ((end (+ onset duration))
        (fade (min *note-fade* (/ duration 2))))
    (list (list onset frequency 0)
          (list (+ onset fade) frequency amplitude)
          (list (- end fade) frequency amplitude)
          (list end frequency 0))))

(defun write-tracks (path tracks sample-rate)
  "Write TRACKS to PATH as a fortissimo tracks file. Each one starts at phase 0."
  (with-open-file (stream path
                          :direction :output
                          :if-exists :supersede
                          :if-does-not-exist :create)
    (format stream "# fortissimo-tracks sample_rate=~D~%" (round sample-rate))
    (format stream "# id time frequency amplitude phase~%")
    (loop for track in tracks
          for id from 1
          do (dolist (point track)
               (format stream "~D~{ ~,8F~} 0~%"
                       id
                       (mapcar #'(lambda (value) (float value 1d0)) point)))))
  path)
