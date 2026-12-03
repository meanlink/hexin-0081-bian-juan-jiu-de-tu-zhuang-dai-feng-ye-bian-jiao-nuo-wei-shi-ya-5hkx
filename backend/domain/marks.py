from decimal import Decimal
from pydantic import BaseModel, Field

from core.errors import DomainError
from domain.archive import bag, track


class RepressPoint(BaseModel):
    mark_cm: int = Field(ge=1, le=150)
    shift_mm: Decimal = Field(ge=-12, le=12, decimal_places=2)


class FoldPoint(RepressPoint):
    crease_width_mm: Decimal = Field(ge=0, le=12, decimal_places=2)
    dark_fraction: Decimal = Field(ge=0, le=1, decimal_places=3)


def marks(conn, ref):
    return conn.execute(
        "SELECT * FROM fold_marks WHERE track_ref=%s ORDER BY mark_cm", (ref,),
    ).fetchall()


def record(conn, ref, form):
    item = track(conn, ref, lock=True)
    if form.mark_cm > bag(conn, item["bag_code"])["length_cm"]:
        raise DomainError(409, "Fold mark lies beyond the measured envelope edge")
    if conn.execute("SELECT 1 FROM fold_inspections WHERE track_ref=%s", (ref,)).fetchone():
        raise DomainError(409, "The paper edge trace is frozen after benchmarking")
    if len(marks(conn, ref)) >= 60:
        raise DomainError(409, "One edge holds at most sixty fold marks")
    return conn.execute(
        """INSERT INTO fold_marks (track_ref,mark_cm,shift_mm,crease_width_mm,dark_fraction)
           VALUES (%(ref)s,%(mark_cm)s,%(shift_mm)s,%(crease_width_mm)s,%(dark_fraction)s)
           RETURNING *""", {**form.model_dump(), "ref": ref},
    ).fetchone()
