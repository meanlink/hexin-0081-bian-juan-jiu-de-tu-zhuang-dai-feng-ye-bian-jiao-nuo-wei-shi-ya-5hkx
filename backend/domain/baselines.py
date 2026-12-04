"""Versioned fold baselines.

A baseline is one frozen LOF generation for an edge: the per-station evidence
(shift used for detection, original crease width and dark fraction) together
with the resulting negative factors and outlier flags.

The initial benchmark publishes version 1. Every successfully signed
correction reruns detection from the latest ordered retrace (retest shifts +
original width/dark) and publishes the next version in the same transaction as
the sign. ``fold_inspections`` / ``fold_outliers`` stay as the mirror of the
current baseline so the existing inspection API keeps its shape.
"""
from hashlib import sha256
import json

from core.errors import DomainError


def fingerprint(rows) -> str:
    return sha256(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()


def current_baseline_id(conn, track_ref):
    row = conn.execute(
        "SELECT baseline_id FROM fold_inspections WHERE track_ref=%s", (track_ref,),
    ).fetchone()
    if row is not None and row["baseline_id"] is not None:
        return row["baseline_id"]
    row = conn.execute(
        "SELECT id FROM fold_baselines WHERE track_ref=%s ORDER BY version DESC LIMIT 1",
        (track_ref,),
    ).fetchone()
    return row["id"] if row is not None else None


def snapshot(conn, baseline_id):
    """Full baseline generation with ordered per-point scores."""
    if baseline_id is None:
        return None
    base = conn.execute(
        """SELECT id, track_ref, version, origin, correction_ref, sample_count,
                  trace_digest, created_by, created_at
           FROM fold_baselines WHERE id=%s""",
        (baseline_id,),
    ).fetchone()
    if base is None:
        return None
    base["scores"] = conn.execute(
        """SELECT mark_cm, shift_mm, crease_width_mm, dark_fraction,
                  negative_factor, flagged
           FROM fold_baseline_points WHERE baseline_id=%s ORDER BY mark_cm""",
        (baseline_id,),
    ).fetchall()
    return base


def list_for_track(conn, track_ref):
    rows = conn.execute(
        """SELECT b.id, b.version, b.origin, b.correction_ref, b.sample_count,
                  b.trace_digest, b.created_by, b.created_at,
                  (SELECT count(*) FROM fold_baseline_points p
                    WHERE p.baseline_id = b.id AND p.flagged) AS flagged_count
           FROM fold_baselines b
           WHERE b.track_ref=%s ORDER BY b.version""",
        (track_ref,),
    ).fetchall()
    for row in rows:
        row["flagged_marks"] = [
            point["mark_cm"]
            for point in conn.execute(
                "SELECT mark_cm FROM fold_baseline_points "
                "WHERE baseline_id=%s AND flagged ORDER BY mark_cm",
                (row["id"],),
            ).fetchall()
        ]
    return rows


def publish(conn, track_ref, *, origin, point_rows, actor=None,
            correction_ref=None, digest=None):
    """Insert a new baseline generation and mirror it to the current tables.

    ``point_rows`` must be an iterable of mappings with keys
    mark_cm, shift_mm, crease_width_mm, dark_fraction, negative_factor,
    flagged. The caller runs LOF first; any failure raises before this is
    called so the sign transaction simply rolls back and the old baseline
    keeps serving.
    """
    point_rows = list(point_rows)
    if len(point_rows) < 8:
        raise DomainError(409, "Fold density needs at least eight measured stations on one edge")

    version = conn.execute(
        "SELECT coalesce(max(version), 0) + 1 AS version FROM fold_baselines "
        "WHERE track_ref=%s",
        (track_ref,),
    ).fetchone()["version"]

    if digest is None:
        evidence = [
            {key: row[key] for key in ("mark_cm", "shift_mm", "crease_width_mm", "dark_fraction")}
            for row in point_rows
        ]
        digest = fingerprint(evidence)

    base = conn.execute(
        """INSERT INTO fold_baselines
               (track_ref, version, origin, correction_ref, sample_count,
                trace_digest, created_by)
           VALUES (%s, %s, %s, %s, %s, %s, %s)
           RETURNING *""",
        (track_ref, version, origin, correction_ref, len(point_rows), digest, actor),
    ).fetchone()

    # fold_outliers has a FK to fold_inspections, so the current header must
    # exist (or be refreshed) before mirroring scores.
    conn.execute(
        """INSERT INTO fold_inspections
               (track_ref, sample_count, trace_digest, baseline_id, version)
           VALUES (%s, %s, %s, %s, %s)
           ON CONFLICT (track_ref) DO UPDATE SET
               sample_count = EXCLUDED.sample_count,
               trace_digest = EXCLUDED.trace_digest,
               baseline_id = EXCLUDED.baseline_id,
               version = EXCLUDED.version""",
        (track_ref, len(point_rows), digest, base["id"], version),
    )

    with conn.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO fold_baseline_points
                   (baseline_id, mark_cm, shift_mm, crease_width_mm, dark_fraction,
                    negative_factor, flagged)
               VALUES (%(baseline_id)s, %(mark_cm)s, %(shift_mm)s,
                       %(crease_width_mm)s, %(dark_fraction)s,
                       %(negative_factor)s, %(flagged)s)""",
            [{**row, "baseline_id": base["id"]} for row in point_rows],
        )
        cursor.executemany(
            """INSERT INTO fold_outliers (track_ref, mark_cm, negative_factor, flagged)
               VALUES (%s, %s, %s, %s)
               ON CONFLICT (track_ref, mark_cm) DO UPDATE SET
                   negative_factor = EXCLUDED.negative_factor,
                   flagged = EXCLUDED.flagged""",
            [
                (track_ref, row["mark_cm"], row["negative_factor"], row["flagged"])
                for row in point_rows
            ],
        )

    return base
