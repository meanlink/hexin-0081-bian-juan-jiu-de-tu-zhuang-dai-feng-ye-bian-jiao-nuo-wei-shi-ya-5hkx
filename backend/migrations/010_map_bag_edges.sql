CREATE TABLE map_bags (
    code text PRIMARY KEY,
    drawer text NOT NULL,
    length_cm smallint NOT NULL CHECK (length_cm BETWEEN 20 AND 150)
);
CREATE TABLE edge_tracks (
    ref text PRIMARY KEY,
    bag_code text NOT NULL REFERENCES map_bags(code),
    side text NOT NULL CHECK (side IN ('left','right','top','bottom')),
    UNIQUE (bag_code,side)
);
CREATE TABLE fold_marks (
    track_ref text NOT NULL REFERENCES edge_tracks(ref),
    mark_cm smallint NOT NULL CHECK (mark_cm BETWEEN 1 AND 150),
    shift_mm numeric(5,2) NOT NULL CHECK (shift_mm BETWEEN -12 AND 12),
    crease_width_mm numeric(5,2) NOT NULL CHECK (crease_width_mm BETWEEN 0 AND 12),
    dark_fraction numeric(4,3) NOT NULL CHECK (dark_fraction BETWEEN 0 AND 1),
    PRIMARY KEY (track_ref,mark_cm)
);
