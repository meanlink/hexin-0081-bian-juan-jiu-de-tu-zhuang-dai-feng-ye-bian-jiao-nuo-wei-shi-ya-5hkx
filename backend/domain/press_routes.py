from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from core.access import allow
from core.db import transaction
from domain.baselines import snapshot
from domain.corrections import CorrectionForm, correction, report, start
from domain.repress import RetestForm, score, sign

router = APIRouter(tags=["Repress along the original edge"])


@router.post("/edges/{ref}/corrections", status_code=201)
def open_press(ref: str, form: CorrectionForm, user=Depends(allow("operator"))):
    with transaction() as conn:
        return start(conn, ref, form, user["username"])


@router.get("/corrections/{ref}")
def press_history(ref: str, _user=Depends(allow())):
    with transaction() as conn:
        return report(conn, ref)


@router.get("/corrections/{ref}/baseline")
def press_opening_baseline(ref: str, _user=Depends(allow())):
    """The baseline frozen when this correction order was opened."""
    with transaction() as conn:
        item = correction(conn, ref)
        return snapshot(conn, item["opened_baseline_id"]) or {}


@router.post("/corrections/{ref}/retest", status_code=201)
def remeasure(ref: str, form: RetestForm, user=Depends(allow("operator"))):
    with transaction() as conn:
        return score(conn, ref, form, user["username"])


@router.post("/corrections/{ref}/sign")
def approve_press(ref: str, user=Depends(allow("admin"))):
    with transaction() as conn:
        outcome = sign(conn, ref, user["username"])
        if outcome["kind"] == "bounced":
            # The bounce state transition commits with this transaction; the
            # structured body carries the opening baseline, retests and the
            # new outliers so the operator can decide on recollecting.
            return JSONResponse(status_code=409, content=jsonable_encoder(outcome["body"]))
        return outcome["report"]
