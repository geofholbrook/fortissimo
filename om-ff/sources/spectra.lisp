;;;===================================================
;;; om-ff spectra
;;; Read spectra as lists, and turn them into chord-seqs.
;;;
;;; A spectrum is a list of (frequency amplitude) pairs: Hz and linear
;;; amplitude, where 1 is a full-scale sine.
;;;===================================================

(in-package ff)

(defun load-spectrum (path)
  "Read a fortissimo spectrum file and return (frequency amplitude) pairs."
  (with-open-file (stream path :direction :input)
    (loop for line = (read-line stream nil)
          while line
          for pair = (parse-spectrum-line line)
          when pair collect pair)))

(defun parse-spectrum-line (line)
  "Return (frequency amplitude), or NIL for comments and blanks."
  (let ((text (string-trim '(#\Space #\Tab #\Return) line)))
    (when (and (> (length text) 0) (char/= (char text 0) #\#))
      (with-input-from-string (stream text)
        (let ((pair (loop repeat 2 collect (read stream nil nil))))
          (unless (spectrum-pair-p pair)
            (error "bad spectrum line: ~A" line))
          pair)))))

(defun spectrum-pair-p (pair)
  (and (listp pair)
       (= (length pair) 2)
       (every #'realp pair)
       (> (first pair) 0)
       (>= (second pair) 0)))

(defun spectra-to-chord-seq (spectra &optional onsets)
  "Return a chord-seq with one chord for each spectrum.

SPECTRA is one spectrum or a list of spectra. ONSETS is a list of times in ms."
  (let* ((spectra (spectrum-list spectra))
         (times (chord-times onsets (length spectra)))
         (peak (loudest-amplitude spectra))
         ;; A chord-seq repeats the previous chord when it is given an empty
         ;; one, so silent spectra are left out. The gap stays.
         (chords (loop for spectrum in spectra
                       for (onset end) on times
                       when spectrum
                       collect (list spectrum onset (- end onset)))))
    (make-instance 'om::chord-seq
                   :lmidic (mapcar #'(lambda (chord) (spectrum-midics (first chord))) chords)
                   :lonset (append (mapcar #'second chords) (last times))
                   :ldur (mapcar #'(lambda (chord)
                                     (make-list (length (first chord))
                                                :initial-element (third chord)))
                                 chords)
                   :lvel (mapcar #'(lambda (chord) (spectrum-velocities (first chord) peak))
                                 chords))))

(defun spectrum-list (spectra)
  "Return SPECTRA as a list of spectra, and signal an error for bad data."
  (unless (listp spectra)
    (error "expected a list of (frequency amplitude) pairs, but got ~S" spectra))
  (let ((all (if (and (consp (first spectra)) (atom (first (first spectra))))
                 (list spectra)
               spectra)))
    (dolist (spectrum all)
      (unless (listp spectrum)
        (error "expected a list of (frequency amplitude) pairs, but got ~S" spectrum))
      (dolist (pair spectrum)
        (unless (spectrum-pair-p pair)
          (error "expected a (frequency amplitude) pair, but got ~S" pair))))
    (unless (some #'identity all)
      (error "the spectrum is empty"))
    all))

(defun chord-times (onsets count)
  "Return COUNT onsets and the end of the last chord, in whole ms.

As in a chord-seq, missing onsets repeat the last interval, or 1000 ms."
  (unless (and (listp onsets) (every #'realp onsets))
    (error "onsets must be a list of times in ms"))
  (let* ((given (mapcar #'round (or onsets '(0))))
         (interval (if (rest given)
                       (- (first (last given)) (first (last given 2)))
                     1000))
         (times (loop repeat (1+ count)
                      for time = (pop given) then (or (pop given) (+ time interval))
                      collect time)))
    (unless (and (>= (first times) 0) (apply #'< times))
      (error "onsets must be increasing times in ms, 0 or later"))
    times))

(defun spectrum-midics (spectrum)
  "Return pitches in midicents, without rounding to a tempered scale."
  (mapcar #'(lambda (pair) (om::f->mc (first pair) 0)) spectrum))

(defun loudest-amplitude (spectra)
  (loop for spectrum in spectra
        maximize (loop for pair in spectrum maximize (second pair))))

(defun spectrum-velocities (spectrum peak)
  "Return velocities proportional to amplitude, where PEAK is 127.

ff:oscillators reads velocities the same way, so the balance is kept."
  (mapcar #'(lambda (pair)
              (if (> peak 0)
                  (max 1 (round (* 127 (/ (second pair) peak))))
                1))
          spectrum))
