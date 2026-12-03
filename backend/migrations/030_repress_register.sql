CREATE TABLE press_corrections (
    ref text PRIMARY KEY,
    track_ref text NOT NULL UNIQUE,
    target_mark_cm smallint NOT NULL,
    operator text NOT NULL REFERENCES users(username),
    phase text NOT NULL DEFAULT 'needs_trace'
        CHECK (phase IN ('needs_trace','drifted','reviewable','signed')),
    signed_by text REFERENCES users(username),
    FOREIGN KEY (track_ref,target_mark_cm) REFERENCES fold_outliers(track_ref,mark_cm),
    UNIQUE (ref,track_ref),
    CHECK ((phase='signed')=(signed_by IS NOT NULL))
);
CREATE TABLE repress_trials (
    correction_ref text NOT NULL REFERENCES press_corrections(ref),
    attempt smallint NOT NULL CHECK (attempt >= 1),
    state text NOT NULL CHECK (state IN ('drifted','matched')),
    remeasured_by text NOT NULL REFERENCES users(username),
    PRIMARY KEY (correction_ref,attempt)
);
CREATE TABLE repress_marks (
    correction_ref text NOT NULL,
    track_ref text NOT NULL,
    attempt smallint NOT NULL,
    mark_cm smallint NOT NULL,
    shift_mm numeric(5,2) NOT NULL CHECK (shift_mm BETWEEN -12 AND 12),
    PRIMARY KEY (correction_ref,attempt,mark_cm),
    FOREIGN KEY (correction_ref,attempt) REFERENCES repress_trials(correction_ref,attempt),
    FOREIGN KEY (correction_ref,track_ref) REFERENCES press_corrections(ref,track_ref),
    FOREIGN KEY (track_ref,mark_cm) REFERENCES fold_marks(track_ref,mark_cm)
);
