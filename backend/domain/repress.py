from decimal import Decimal

from pydantic import BaseModel, Field

from core.errors import DomainError
from domain.archive import Side, track
from domain.baselines import current_baseline_id, publish, snapshot
from domain.corrections import correction, report
from domain.lof import detect
from domain.marks import RepressPoint, marks


class RetestForm(BaseModel):
    side: Side
    points: list[RepressPoint] = Field(min_length=8, max_length=60)


# A retest is accepted while the order is waiting for its first trace, after a
# failed trace, or after a concurrent sign was bounced back for re-collection.
RETEST_PHASES = ("needs_trace", "drifted", "returned")

TARGET_TOLERANCE = Decimal("0.50")
OTHER_TOLERANCE = Decimal("0.25")


def _opening_reference(conn, item):
    """Other-point offset reference pinned at order opening (开单时的基准)."""
    baseline_id = item.get("opened_baseline_id")
    if baseline_id is not None:
        rows = conn.execute(
            "SELECT mark_cm, shift_mm FROM fold_baseline_points "
            "WHERE baseline_id=%s ORDER BY mark_cm",
            (baseline_id,),
        ).fetchall()
        if rows:
            return {row["mark_cm"]: row["shift_mm"] for row in rows}
    # Orders created before baseline generations existed keep the frozen trace.
    return {row["mark_cm"]: row["shift_mm"] for row in marks(conn, item["track_ref"])}


def score(conn, ref, form, actor):
    item = correction(conn, ref, lock=True)
    if item["phase"] in ("reviewable", "signed"):
        raise DomainError(409, "This press already has a matching full-edge trace")
    if item["phase"] not in RETEST_PHASES:
        raise DomainError(409, "This press cannot accept a retest in its current phase")

    original = track(conn, item["track_ref"])
    if original["side"] != form.side:
        raise DomainError(409, "Rescan the original fold edge instead of a different bag side")

    base = _opening_reference(conn, item)
    observed = {point.mark_cm: point.shift_mm for point in form.points}
    if list(base) != [point.mark_cm for point in form.points]:
        raise DomainError(409, "Retest must follow the exact original ordered fold marks")

    target = item["target_mark_cm"]
    passed = (
        abs(observed[target]) <= TARGET_TOLERANCE
        and all(
            abs(observed[mark] - reference) <= OTHER_TOLERANCE
            for mark, reference in base.items()
            if mark != target
        )
    )

    attempt = conn.execute(
        "SELECT coalesce(max(attempt), 0) + 1 AS n FROM repress_trials "
        "WHERE correction_ref=%s",
        (ref,),
    ).fetchone()["n"]
    conn.execute(
        """INSERT INTO repress_trials (correction_ref, attempt, state, remeasured_by)
           VALUES (%s, %s, %s, %s)""",
        (ref, attempt, "matched" if passed else "drifted", actor),
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO repress_marks (correction_ref, track_ref, attempt, mark_cm, shift_mm)
               VALUES (%s, %s, %s, %s, %s)""",
            [
                (ref, original["ref"], attempt, mark, value)
                for mark, value in observed.items()
            ],
        )

    conn.execute(
        "UPDATE press_corrections SET phase=%s WHERE ref=%s",
        ("reviewable" if passed else "drifted", ref),
    )
    if passed:
        # The matched trace is reconciled with the baseline currently active;
        # for a re-collected order this is the newer baseline that bounced it.
        current_id = current_baseline_id(conn, original["ref"])
        conn.execute(
            "UPDATE press_corrections SET accept_baseline_id=%s WHERE ref=%s",
            (current_id, ref),
        )
    return report(conn, ref)


def _bounce(conn, item, current_id):
    """Later sign of two orders sharing one baseline: reject and return."""
    target_row = conn.execute(
        "SELECT flagged FROM fold_outliers WHERE track_ref=%s AND mark_cm=%s",
        (item["track_ref"], item["target_mark_cm"]),
    ).fetchone()
    target_still_outlier = bool(target_row is not None and target_row["flagged"])

    conn.execute(
        """UPDATE press_corrections
           SET phase='returned',
               bounce_count = bounce_count + 1,
               last_bounce_baseline_id = %s
           WHERE ref=%s""",
        (current_id, item["ref"]),
    )
    current = snapshot(conn, current_id)
    if target_still_outlier:
        detail = (
            "Concurrent sign rejected: the opening baseline was superseded by an "
            f"earlier signed correction on this edge; target {item['target_mark_cm']}cm "
            "is still flagged under the new baseline, so recollect the full edge in "
            "the original order before signing again."
        )
    else:
        detail = (
            "Concurrent sign rejected: the opening baseline was superseded by an "
            f"earlier signed correction on this edge; target {item['target_mark_cm']}cm "
            "is no longer flagged under the new baseline, so no recollect is required."
        )
    body = {
        "code": "sign_bounced_baseline_superseded",
        "detail": detail,
        "ref": item["ref"],
        "track_ref": item["track_ref"],
        "target_mark_cm": item["target_mark_cm"],
        "target_still_outlier": target_still_outlier,
        "baseline_id": current_id,
        "baseline_version": current["version"] if current is not None else None,
        "current_baseline": current,
        "report": report(conn, item["ref"]),
    }
    return {"kind": "bounced", "body": body}


def _apply_sign(conn, item, actor):
    track_ref = item["track_ref"]
    latest = conn.execute(
        "SELECT attempt FROM repress_trials WHERE correction_ref=%s "
        "ORDER BY attempt DESC LIMIT 1",
        (item["ref"],),
    ).fetchone()
    if latest is None:
        raise DomainError(409, "No retest trace is available for this correction")
    attempt = latest["attempt"]
    retest_shifts = {
        row["mark_cm"]: row["shift_mm"]
        for row in conn.execute(
            "SELECT mark_cm, shift_mm FROM repress_marks "
            "WHERE correction_ref=%s AND attempt=%s",
            (item["ref"], attempt),
        ).fetchall()
    }

    # 用复采移量 + 原压痕宽度、暗份额重跑离群检测。
    features = []
    for original_mark in marks(conn, track_ref):
        mark_cm = original_mark["mark_cm"]
        if mark_cm not in retest_shifts:
            raise DomainError(409, f"Latest retrace is missing original station {mark_cm}cm")
        features.append({
            "mark_cm": mark_cm,
            "shift_mm": retest_shifts[mark_cm],
            "crease_width_mm": original_mark["crease_width_mm"],
            "dark_fraction": original_mark["dark_fraction"],
        })

    # Detection runs before any sign write: a failure raises and the whole
    # transaction rolls back, so the sign does not take effect and the old
    # baseline keeps serving (检测失败，旧基准照用).
    detected = detect(features)
    rows_by_mark = {row["mark_cm"]: row for row in features}
    point_rows = []
    for mark_cm, factor, flagged in detected:
        point_rows.append({
            **rows_by_mark[mark_cm],
            "negative_factor": factor,
            "flagged": flagged,
        })

    new_baseline = publish(
        conn, track_ref, origin="sign", point_rows=point_rows,
        actor=actor, correction_ref=item["ref"],
    )
    # 签单、新基准和检测结果在同一事务内一起生效。
    conn.execute(
        """UPDATE press_corrections
           SET phase='signed', signed_by=%s, signed_at=now(),
               signed_baseline_id=%s
           WHERE ref=%s""",
        (actor, new_baseline["id"], item["ref"]),
    )
    return {"kind": "signed", "report": report(conn, item["ref"]),
            "baseline_id": new_baseline["id"], "replayed": False}


def sign(conn, ref, actor):
    item = correction(conn, ref)

    # 签发超时重试：同一单已签发时幂等返回原签单结果，不新增任何签单。
    if item["phase"] == "signed":
        result = report(conn, ref)
        result["sign_replay"] = True
        return {"kind": "signed", "report": result, "baseline_id": item["signed_baseline_id"],
                "replayed": True}

    if item["phase"] != "reviewable":
        raise DomainError(409, "Sign only a fully matched original-edge retest")

    # 同一封边的签单/开单串行化，保证“同一基准两单并发签发”的先后可判定。
    track(conn, item["track_ref"], lock=True)
    item = correction(conn, ref, lock=True)

    if item["phase"] == "signed":
        result = report(conn, ref)
        result["sign_replay"] = True
        return {"kind": "signed", "report": result, "baseline_id": item["signed_baseline_id"],
                "replayed": True}
    if item["phase"] != "reviewable":
        raise DomainError(409, "Sign only a fully matched original-edge retest")

    current_id = current_baseline_id(conn, item["track_ref"])
    anchored = item.get("accept_baseline_id")
    if anchored is not None and anchored != current_id:
        return _bounce(conn, item, current_id)

    return _apply_sign(conn, item, actor)
