;;;===================================================
;;; om-ff resonances
;;; Read and write resonance models as lists.
;;;
;;; A model is a list of (frequency amplitude bandwidth) records:
;;; Hz, linear amplitude, and 3 dB bandwidth in Hz.
;;;===================================================

(in-package ff)

(defun list-reson-synth (resonances &optional cutoff-db max-duration impulse)
  "Run fortissimo reson-synth on a list of resonances and return a sound.

A list has no sample rate, so the OpenMusic audio preference is used."
  (check-resonances resonances)
  (let* ((name #P"resonances")
         (suffix (unused-suffix name "reson-synth"))
         (model-path (tmp-output-path name suffix "txt"))
         (output-path (numbered-output-path name suffix 1)))
    (write-resonances model-path resonances om::*audio-sr*)
    (sound-from-kernel
     output-path
     (run-ff (append (list "reson-synth" (namestring model-path)
                           "-o" (namestring output-path))
                     (optional-flag "--cutoff-db" cutoff-db)
                     (optional-flag "--max-duration" max-duration)
                     (optional-flag "--impulse" impulse)))
     "reson-synth")))

(defun check-resonances (resonances)
  "Signal an error unless RESONANCES is a list of three-number records."
  (unless (and resonances (listp resonances))
    (error "the resonance model is empty; expected (frequency amplitude bandwidth) records"))
  (dolist (record resonances)
    (unless (resonance-record-p record)
      (error "expected a (frequency amplitude bandwidth) record, but got ~S" record))))

(defun resonance-record-p (record)
  (and (listp record)
       (= (length record) 3)
       (every #'realp record)))

(defun write-resonances (path resonances sample-rate)
  "Write RESONANCES to PATH as a fortissimo model file."
  (with-open-file (stream path
                          :direction :output
                          :if-exists :supersede
                          :if-does-not-exist :create)
    (format stream "# fortissimo-modres sample_rate=~D~%" (round sample-rate))
    (format stream "# frequency amplitude bandwidth~%")
    (dolist (record resonances)
      (format stream "~{~,8F~^ ~}~%"
              (mapcar #'(lambda (value) (float value 1d0)) record))))
  path)

(defun load-resonances (path)
  "Read a fortissimo model file and return its resonance records."
  (with-open-file (stream path :direction :input)
    (loop for line = (read-line stream nil)
          while line
          for record = (parse-resonance-line line)
          when record collect record)))

(defun parse-resonance-line (line)
  "Return (frequency amplitude bandwidth), or NIL for comments and blanks."
  (let ((text (string-trim '(#\Space #\Tab #\Return) line)))
    (when (and (> (length text) 0) (char/= (char text 0) #\#))
      (with-input-from-string (stream text)
        (let ((record (loop repeat 3 collect (read stream nil nil))))
          (unless (resonance-record-p record)
            (error "bad resonance line: ~A" line))
          record)))))
