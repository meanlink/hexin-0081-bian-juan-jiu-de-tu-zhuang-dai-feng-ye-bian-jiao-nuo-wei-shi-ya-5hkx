from hashlib import sha256
import json

from core.errors import DomainError
from domain.archive import track
from domain.baselines import publish
from domain.lof import detect
from domain.marks import marks


def inspection(conn, ref):
    row = conn.execute("SELECT * FROM fold_inspections WHERE track_ref=%s", (ref,)).fetchone()
    if row is None:
        raise DomainError(404, "No local fold-density report")
    row["scores"] = conn.execute(
        "SELECT * FROM fold_outliers WHERE track_ref=%s ORDER BY mark_cm", (ref,),
    ).fetchall()
    return row


def benchmark(conn, ref):
    track(conn, ref, lock=True)
    if conn.execute("SELECT 1 FROM fold_inspections WHERE track_ref=%s", (ref,)).fetchone():
        return inspection(conn, ref)
    source = marks(conn, ref)
    result = detect(source)
    by_mark = {row["mark_cm"]: row for row in source}
    point_rows = []
    for mark_cm, factor, flagged in result:
        original = by_mark[mark_cm]
        point_rows.append({
            "mark_cm": mark_cm,
            "shift_mm": original["shift_mm"],
            "crease_width_mm": original["crease_width_mm"],
            "dark_fraction": original["dark_fraction"],
            "negative_factor": factor,
            "flagged": flagged,
        })
    # Keep the original trace fingerprint semantics for the v1 baseline.
    fingerprint = sha256(
        json.dumps(source, sort_keys=True, default=str).encode(),
    ).hexdigest()
    publish(conn, ref, origin="benchmark", point_rows=point_rows, digest=fingerprint)
    return inspection(conn, ref)
