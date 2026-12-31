;;;===================================================
;;; om-ff markers
;;; Split a sound at its markers, and join sounds into one with markers.
;;;
;;; These functions are local. They copy WAV frames without converting
;;; them. Samples change only where joined sounds overlap.
;;;===================================================

(in-package ff)

(defstruct wav
  format        ; body of the fmt chunk, copied to output files unchanged
  tag           ; sample encoding: 1 is PCM, 3 is float
  channels
  sample-rate
  bits
  frame-bytes   ; bytes per frame, all channels together
  data)         ; body of the data chunk

(defun split-sound-at-markers (sound)
  "Cut SOUND at each marker and return the pieces as a list of sounds."
  (let* ((source-path (sound-file-path sound))
         (wav (read-wav-file source-path))
         (cuts (marker-frames (slot-value sound 'om::markers) wav))
         (starts (cons 0 cuts))
         (ends (append cuts (list (wav-frames wav))))
         (paths (unused-output-paths source-path "split" (length starts))))
    (loop for start in starts
          for end in ends
          for path in paths
          do (write-wav-file path wav (list (wav-slice wav start end)))
          collect (load-wav-sound path))))

(defun join-sounds-with-markers (sounds &optional positions)
  "Join SOUNDS into one sound with a marker where each sound begins.

POSITIONS is NIL to place the sounds end to end, a list of times in
milliseconds, or a sound whose markers are used."
  (unless (and sounds (listp sounds))
    (error "join-sounds needs a list of sounds"))
  (let* ((source-paths (mapcar #'sound-file-path sounds))
         (wavs (mapcar #'read-wav-file source-paths))
         (first-wav (first wavs)))
    (loop for wav in (rest wavs)
          for path in (rest source-paths)
          do (check-same-format first-wav wav path))
    (let ((onsets (join-onsets wavs positions))
          (path (first (unused-output-paths (first source-paths) "join" 1))))
      (write-wav-file path first-wav (list (place-wavs wavs onsets)))
      (let ((sound (load-wav-sound path)))
        (setf (slot-value sound 'om::markers)
              (onset-markers onsets (wav-sample-rate first-wav)))
        sound))))

(defun join-onsets (wavs positions)
  "Return the start frame of each wav."
  (let* ((rate (wav-sample-rate (first wavs)))
         (onsets (cond ((null positions) (end-to-end-onsets wavs))
                       ((typep positions 'sound) (sound-marker-onsets positions rate))
                       ((listp positions) (millisecond-onsets positions rate))
                       (t (error "markers must be a list of times in ms, or a sound")))))
    (when (< (length onsets) (length wavs))
      (error "join-sounds has ~D sounds but only ~D position~:P to place them at"
             (length wavs) (length onsets)))
    (subseq onsets 0 (length wavs))))

(defun end-to-end-onsets (wavs)
  (loop for wav in wavs
        for onset = 0 then (+ onset size)
        for size = (wav-frames wav)
        collect onset))

(defun sound-marker-onsets (sound rate)
  "Return the markers of SOUND as frames in time order, always starting at 0."
  (let ((frames (mapcar #'(lambda (time) (round (* (rational time) rate)))
                        (slot-value sound 'om::markers))))
    (sort (remove-duplicates (cons 0 (remove-if #'minusp frames))) #'<)))

(defun millisecond-onsets (times rate)
  (mapcar #'(lambda (time)
              (unless (and (realp time) (>= time 0))
                (error "expected a time in ms, 0 or later, but got ~S" time))
              (round (* (rational time) rate) 1000))
          times))

(defun onset-markers (onsets rate)
  "Return ONSETS in seconds, in time order. The start of the file gets no marker.

Double floats keep the times exact to the sample in long files."
  (mapcar #'(lambda (frame) (/ frame (float rate 1d0)))
          (sort (remove-duplicates (remove 0 onsets)) #'<)))

(defun place-wavs (wavs onsets)
  "Return data bytes with each wav starting at its onset frame.

Gaps are silent and overlapping sounds are added together. Samples that
do not overlap are copied unchanged."
  (let* ((format (first wavs))
         (frame-bytes (wav-frame-bytes format))
         (width (floor frame-bytes (wav-channels format)))
         (total (loop for wav in wavs
                      for onset in onsets
                      maximize (+ onset (wav-frames wav))))
         (output (make-array (* total frame-bytes)
                             :element-type '(unsigned-byte 8)
                             ;; 8-bit WAV samples are unsigned, centered on 128.
                             :initial-element (if (and (= width 1) (= (wav-tag format) 1))
                                                  128
                                                0)))
         (filled 0))
    (loop for (onset . wav) in (stable-sort (mapcar #'cons onsets wavs) #'< :key #'car)
          for data = (wav-data wav)
          for start = (* onset frame-bytes)
          for overlap = (max 0 (min (length data) (- filled start)))
          do (when (> overlap 0)
               (unless (= (wav-tag format) 1)
                 (error "sounds that overlap must be PCM WAVs, not ~A"
                        (describe-format format)))
               (mix-samples output start data overlap width))
             (replace output data :start1 (+ start overlap) :start2 overlap)
             (setf filled (max filled (+ start (length data)))))
    output))

(defun mix-samples (output start data count width)
  "Add the first COUNT bytes of DATA into OUTPUT at START, limited to full scale.

WIDTH is the number of bytes in one sample."
  (declare (type (simple-array (unsigned-byte 8) (*)) output data)
           (type fixnum start count width))
  (let* ((full-scale (ash 1 (1- (* 8 width))))
         (range (* 2 full-scale)))
    (flet ((sample (bytes index)
             (let ((value (little-endian bytes index width)))
               (cond ((= width 1) (- value full-scale))
                     ((>= value full-scale) (- value range))
                     (t value)))))
      (loop for index from 0 below count by width
            for sum = (+ (sample output (+ start index)) (sample data index))
            for limited = (max (- full-scale) (min (1- full-scale) sum))
            for value = (if (= width 1) (+ limited full-scale) limited)
            do (loop for byte from 0 below width
                     do (setf (aref output (+ start index byte))
                              (ldb (byte 8 (* 8 byte)) value)))))))

(defun marker-frames (markers wav)
  "Return the frames strictly inside WAV where MARKERS, in seconds, cut it."
  (let ((frames (mapcar #'(lambda (time)
                            (round (* (rational time) (wav-sample-rate wav))))
                        markers)))
    (sort (remove-duplicates
           (remove-if-not #'(lambda (frame) (< 0 frame (wav-frames wav))) frames))
          #'<)))

(defun check-same-format (expected wav path)
  (unless (equal (wav-signature expected) (wav-signature wav))
    (error "cannot join ~A: it has ~A, but the first sound has ~A"
           (namestring path)
           (describe-format wav)
           (describe-format expected))))

(defun wav-signature (wav)
  (list (wav-tag wav) (wav-channels wav) (wav-sample-rate wav)
        (wav-bits wav) (wav-frame-bytes wav)))

(defun describe-format (wav)
  (format nil "~D channel~:P, ~D Hz, ~D-bit ~A"
          (wav-channels wav)
          (wav-sample-rate wav)
          (wav-bits wav)
          (case (wav-tag wav) (1 "PCM") (3 "float") (t "encoded"))))

(defun wav-frames (wav)
  (floor (length (wav-data wav)) (wav-frame-bytes wav)))

(defun wav-slice (wav start end)
  "Return the data bytes of WAV from frame START up to frame END."
  (subseq (wav-data wav)
          (* start (wav-frame-bytes wav))
          (* end (wav-frame-bytes wav))))

(defun unused-output-paths (source-path kind count)
  "Return COUNT workspace tmp pathnames that no earlier result uses.

Sounds from an earlier evaluation still read their files, so those files
must not be overwritten."
  (loop for run from 1
        for paths = (loop for index from 1 to count
                          collect (tmp-output-path source-path
                                                   (format nil "~A-~D-~3,'0D" kind run index)
                                                   "wav"))
        unless (some #'probe-file paths)
        return paths))

;;; WAV files

(defun read-wav-file (path)
  "Read the format and sample data of the WAV file at PATH."
  (with-open-file (stream path :direction :input :element-type '(unsigned-byte 8))
    (let ((header (read-bytes stream 12))
          (format nil)
          (data nil))
      (unless (and (= (length header) 12)
                   (string= (chunk-id header 0) "RIFF")
                   (string= (chunk-id header 8) "WAVE"))
        (error "not a WAV file: ~A" (namestring path)))
      (loop until (and format data)
            for chunk = (read-bytes stream 8)
            while (= (length chunk) 8)
            do (let ((id (chunk-id chunk 0))
                     (size (little-endian chunk 4 4))
                     (start (file-position stream)))
                 (cond ((string= id "fmt ") (setf format (read-bytes stream size)))
                       ((string= id "data") (setf data (read-bytes stream size))))
                 ;; Chunks are padded to an even length.
                 (file-position stream (min (file-length stream)
                                            (+ start size (mod size 2))))))
      (unless (and format data (>= (length format) 16))
        (error "WAV file has no format or no samples: ~A" (namestring path)))
      (make-wav-from-chunks format data path))))

(defun make-wav-from-chunks (format data path)
  (let* ((tag (little-endian format 0 2))
         (extensible (and (= tag #xFFFE) (>= (length format) 26)))
         (frame-bytes (little-endian format 12 2)))
    (unless (> frame-bytes 0)
      (error "WAV file has a bad format chunk: ~A" (namestring path)))
    (make-wav :format format
              :tag (if extensible (little-endian format 24 2) tag)
              :channels (little-endian format 2 2)
              :sample-rate (little-endian format 4 4)
              :bits (little-endian format 14 2)
              :frame-bytes frame-bytes
              ;; Drop a partial last frame so joined channels stay aligned.
              :data (subseq data 0 (- (length data) (mod (length data) frame-bytes))))))

(defun write-wav-file (path wav blocks)
  "Write the data BLOCKS to PATH in the format of WAV."
  (let* ((format (wav-format wav))
         (format-size (length format))
         (data-size (reduce #'+ blocks :key #'length))
         (riff-size (+ 4
                       8 format-size (mod format-size 2)
                       8 data-size (mod data-size 2))))
    (unless (< riff-size (expt 2 32))
      (error "the joined sound is too long for a WAV file"))
    (with-open-file (stream path
                            :direction :output
                            :if-exists :supersede
                            :if-does-not-exist :create
                            :element-type '(unsigned-byte 8))
      (write-chunk-header stream "RIFF" riff-size)
      (write-id stream "WAVE")
      (write-chunk-header stream "fmt " format-size)
      (write-sequence format stream)
      (when (oddp format-size) (write-byte 0 stream))
      (write-chunk-header stream "data" data-size)
      (dolist (block blocks)
        (write-sequence block stream))
      (when (oddp data-size) (write-byte 0 stream))))
  path)

(defun read-bytes (stream count)
  "Read up to COUNT bytes. The result is shorter at the end of the file."
  (let* ((available (max 0 (- (file-length stream) (file-position stream))))
         (bytes (make-array (min count available) :element-type '(unsigned-byte 8))))
    (read-sequence bytes stream)
    bytes))

(defun chunk-id (bytes start)
  (map 'string #'code-char (subseq bytes start (+ start 4))))

(defun little-endian (bytes start count)
  (loop for index from 0 below count
        sum (ash (aref bytes (+ start index)) (* 8 index))))

(defun write-id (stream id)
  (loop for char across id do (write-byte (char-code char) stream)))

(defun write-chunk-header (stream id size)
  (write-id stream id)
  (loop for index from 0 below 4
        do (write-byte (ldb (byte 8 (* 8 index)) size) stream)))
