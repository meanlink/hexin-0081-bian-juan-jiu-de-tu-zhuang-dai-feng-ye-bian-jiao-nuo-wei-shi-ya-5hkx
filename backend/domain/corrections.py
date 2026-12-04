from pydantic import BaseModel, ConfigDict, Field

from core.errors import DomainError
from domain.archive import track
from domain.baselines import current_baseline_id, snapshot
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
    current = inspection(conn, ref)
    # 开单只认当前基准下仍被判为离群的点。
    such = next((r for r in current["scores"] if r["mark_cm"] == form.mark_cm), None)
    if not such or not such["flagged"]:
        raise DomainError(409, "Choose a physically observed LOF-flagged fold mark")
    baseline_id = current.get("baseline_id") or current_baseline_id(conn, ref)
    return conn.execute(
        """INSERT INTO press_corrections
               (ref, track_ref, target_mark_cm, operator,
                opened_baseline_id, accept_baseline_id)
           VALUES (%s, %s, %s, %s, %s, %s) RETURNING *""",
        (form.ref, ref, form.mark_cm, actor, baseline_id, baseline_id),
    ).fetchone()


def report(conn, ref):
    row = correction(conn, ref)
    row["attempts"] = conn.execute(
        "SELECT * FROM repress_trials WHERE correction_ref=%s ORDER BY attempt", (ref,),
    ).fetchall()
    # 复采记录（每次有序全边记录及其逐点移量）。
    row["retests"] = row["attempts"]
    for attempt in row["attempts"]:
        attempt["marks"] = conn.execute(
            """SELECT mark_cm, shift_mm FROM repress_marks
               WHERE correction_ref=%s AND attempt=%s ORDER BY mark_cm""",
            (ref, attempt["attempt"]),
        ).fetchall()

    # 当时的基准：开单时冻结的基准世代及其逐点分数。
    row["baseline"] = snapshot(conn, row.get("opened_baseline_id"))
    row["opening_baseline"] = row["baseline"]
    row["baseline_scores"] = row["baseline"]["scores"] if row["baseline"] is not None else []
    row["baseline_outliers"] = [
        point for point in row["baseline_scores"] if point["flagged"]
    ]

    # 本单签单时重跑检测后一起生效的新基准与新判出的离群点。
    row["signed_baseline"] = snapshot(conn, row.get("signed_baseline_id"))
    row["new_baseline"] = row["signed_baseline"]
    row["new_outliers"] = (
        [point for point in row["signed_baseline"]["scores"] if point["flagged"]]
        if row["signed_baseline"] is not None else []
    )
    row["outliers"] = row["new_outliers"]

    # 当前生效基准与本单目标在其中的离群状态，供后签退回后决定是否重新复采。
    current_id = current_baseline_id(conn, row["track_ref"])
    row["current_baseline"] = snapshot(conn, current_id)
    row["current_outliers"] = (
        [point for point in row["current_baseline"]["scores"] if point["flagged"]]
        if row["current_baseline"] is not None else []
    )
    target = conn.execute(
        "SELECT flagged, negative_factor FROM fold_outliers "
        "WHERE track_ref=%s AND mark_cm=%s",
        (row["track_ref"], row["target_mark_cm"]),
    ).fetchone()
    row["target_still_outlier"] = bool(target is not None and target["flagged"])
    row["target_negative_factor"] = target["negative_factor"] if target is not None else None
    return row
