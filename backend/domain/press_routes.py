from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain.corrections import CorrectionForm, report, start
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


@router.post("/corrections/{ref}/retest", status_code=201)
def remeasure(ref: str, form: RetestForm, user=Depends(allow("operator"))):
    with transaction() as conn:
        return score(conn, ref, form, user["username"])


@router.post("/corrections/{ref}/sign")
def approve_press(ref: str, user=Depends(allow("admin"))):
    with transaction() as conn:
        return sign(conn, ref, user["username"])
