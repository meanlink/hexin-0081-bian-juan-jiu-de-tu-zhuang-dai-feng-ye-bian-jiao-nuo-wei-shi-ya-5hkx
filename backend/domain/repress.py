from decimal import Decimal
from pydantic import BaseModel, Field

from core.errors import DomainError
from domain.archive import Side, track
from domain.corrections import correction, report
from domain.marks import RepressPoint, marks


class RetestForm(BaseModel):
    side: Side
    points: list[RepressPoint] = Field(min_length=8, max_length=60)


def score(conn, ref, form, actor):
    item = correction(conn, ref, lock=True)
    if item["phase"] not in ("needs_trace", "drifted"):
        raise DomainError(409, "This press already has a matching full-edge trace")
    original = track(conn, item["track_ref"])
    if original["side"] != form.side:
        raise DomainError(409, "Rescan the original fold edge instead of a different bag side")
    base = {r["mark_cm"]: r["shift_mm"] for r in marks(conn, original["ref"])}
    observed = {r.mark_cm: r.shift_mm for r in form.points}
    if list(base) != [r.mark_cm for r in form.points]:
        raise DomainError(409, "Retest must follow the exact original ordered fold marks")
    target = item["target_mark_cm"]
    passed = abs(observed[target]) <= Decimal("0.50") and all(
        abs(observed[k] - v) <= Decimal("0.25") for k, v in base.items() if k != target
    )
    attempt = conn.execute(
        "SELECT coalesce(max(attempt),0)+1 AS n FROM repress_trials WHERE correction_ref=%s", (ref,),
    ).fetchone()["n"]
    conn.execute(
        """INSERT INTO repress_trials (correction_ref,attempt,state,remeasured_by)
           VALUES (%s,%s,%s,%s)""", (ref, attempt, "matched" if passed else "drifted", actor),
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO repress_marks (correction_ref,track_ref,attempt,mark_cm,shift_mm)
               VALUES (%s,%s,%s,%s,%s)""",
            [(ref, original["ref"], attempt, mark, value) for mark, value in observed.items()],
        )
    conn.execute(
        "UPDATE press_corrections SET phase=%s WHERE ref=%s", ("reviewable" if passed else "drifted", ref),
    )
    return report(conn, ref)


def sign(conn, ref, actor):
    item = correction(conn, ref, lock=True)
    if item["phase"] != "reviewable":
        raise DomainError(409, "Sign only a fully matched original-edge retest")
    conn.execute(
        "UPDATE press_corrections SET phase='signed',signed_by=%s WHERE ref=%s", (actor, ref),
    )
    return report(conn, ref)
