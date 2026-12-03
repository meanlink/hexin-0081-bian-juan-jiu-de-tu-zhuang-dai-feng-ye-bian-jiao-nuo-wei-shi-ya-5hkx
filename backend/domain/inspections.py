from hashlib import sha256
import json

from core.errors import DomainError
from domain.archive import track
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
    fingerprint = sha256(json.dumps(source, sort_keys=True, default=str).encode()).hexdigest()
    conn.execute(
        """INSERT INTO fold_inspections (track_ref,sample_count,trace_digest)
           VALUES (%s,%s,%s)""", (ref, len(source), fingerprint),
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO fold_outliers (track_ref,mark_cm,negative_factor,flagged)
               VALUES (%s,%s,%s,%s)""", [(ref, *row) for row in result],
        )
    return inspection(conn, ref)
