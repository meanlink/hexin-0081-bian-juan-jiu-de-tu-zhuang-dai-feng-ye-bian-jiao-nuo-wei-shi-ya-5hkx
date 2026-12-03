CREATE TABLE fold_inspections (
    track_ref text PRIMARY KEY REFERENCES edge_tracks(ref),
    sample_count smallint NOT NULL CHECK (sample_count >= 8),
    trace_digest char(64) NOT NULL
);
CREATE TABLE fold_outliers (
    track_ref text NOT NULL REFERENCES fold_inspections(track_ref),
    mark_cm smallint NOT NULL,
    negative_factor numeric(10,5) NOT NULL CHECK (negative_factor <= 0),
    flagged boolean NOT NULL,
    PRIMARY KEY (track_ref,mark_cm),
    FOREIGN KEY (track_ref,mark_cm) REFERENCES fold_marks(track_ref,mark_cm)
);
