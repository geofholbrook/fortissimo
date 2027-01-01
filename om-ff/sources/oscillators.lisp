;;;===================================================
;;; om-ff oscillators
;;; Synthesize scores as sine tones.
;;;===================================================

(in-package ff)

(defun chord-seq-oscillators (chord-seq)
  "Run fortissimo oscillators on the notes of CHORD-SEQ and return a sound.

A chord-seq has no sample rate, so the OpenMusic audio preference is used."
  (let* ((tones (chord-seq-tones chord-seq))
         (name #P"chord-seq")
         (suffix (unused-suffix name "oscillators"))
         (tones-path (tmp-output-path name suffix "txt"))
         (output-path (numbered-output-path name suffix 1)))
    (unless tones
      (error "the chord-seq has no notes"))
    (write-tones tones-path tones om::*audio-sr*)
    (sound-from-kernel output-path
                       (run-ff (list "oscillators" (namestring tones-path)
                                     "-o" (namestring output-path)))
                       "oscillators")))

(defun chord-seq-tones (chord-seq)
  "Return an (onset duration frequency amplitude) record for each note.

Times are in seconds. Amplitude is velocity / 127."
  (loop for onset in (om::lonset chord-seq)
        for midics in (om::lmidic chord-seq)
        for durations in (om::ldur chord-seq)
        for velocities in (om::lvel chord-seq)
        for offsets in (om::loffset chord-seq)
        append (loop for midic in midics
                     for duration in durations
                     for velocity in velocities
                     for offset in offsets
                     collect (list (/ (+ onset offset) 1000)
                                   (/ duration 1000)
                                   (om::mc->f midic)
                                   (/ velocity 127)))))

(defun write-tones (path tones sample-rate)
  "Write TONES to PATH as a fortissimo oscillators file."
  (with-open-file (stream path
                          :direction :output
                          :if-exists :supersede
                          :if-does-not-exist :create)
    (format stream "# fortissimo-oscillators sample_rate=~D~%" (round sample-rate))
    (format stream "# onset duration frequency amplitude~%")
    (dolist (tone tones)
      (format stream "~{~,8F~^ ~}~%"
              (mapcar #'(lambda (value) (float value 1d0)) tone))))
  path)
