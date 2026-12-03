from pydantic import BaseModel, ConfigDict, Field

from core.errors import DomainError
from domain.archive import track
from domain.inspections import inspection


class CorrectionForm(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    ref: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,29}$")
    mark_cm: int = Field(ge=1, le=150)


def correction(conn, ref, lock=False):
    query = "SELECT * FROM press_corrections WHERE ref=%s"
    row = conn.execute(query + (" FOR UPDATE" if lock else ""), (ref,)).fetchone()
    if row is None:
        raise DomainError(404, "Press-corner correction not found")
    return row


def start(conn, ref, form, actor):
    track(conn, ref, lock=True)
    such = next((r for r in inspection(conn, ref)["scores"] if r["mark_cm"] == form.mark_cm), None)
    if not such or not such["flagged"]:
        raise DomainError(409, "Choose a physically observed LOF-flagged fold mark")
    return conn.execute(
        """INSERT INTO press_corrections (ref,track_ref,target_mark_cm,operator)
           VALUES (%s,%s,%s,%s) RETURNING *""", (form.ref, ref, form.mark_cm, actor),
    ).fetchone()


def report(conn, ref):
    row = correction(conn, ref)
    row["attempts"] = conn.execute(
        "SELECT * FROM repress_trials WHERE correction_ref=%s ORDER BY attempt", (ref,),
    ).fetchall()
    for attempt in row["attempts"]:
        attempt["marks"] = conn.execute(
            """SELECT mark_cm,shift_mm FROM repress_marks WHERE correction_ref=%s AND attempt=%s
               ORDER BY mark_cm""", (ref, attempt["attempt"]),
        ).fetchall()
    return row
