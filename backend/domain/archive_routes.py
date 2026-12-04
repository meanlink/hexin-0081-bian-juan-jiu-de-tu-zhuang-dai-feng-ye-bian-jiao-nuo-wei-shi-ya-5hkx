from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.jobs import enqueue
from domain.archive import TrackForm, bag, register, track
from domain.baselines import list_for_track
from domain.inspections import inspection
from domain.marks import FoldPoint, marks, record

router = APIRouter(tags=["Map bag fold measurements"])


@router.get("/bags/{code}")
def inventory(code: str, _user=Depends(allow())):
    with transaction() as conn:
        item = bag(conn, code)
        return {**item, "tracks": conn.execute(
            "SELECT * FROM edge_tracks WHERE bag_code=%s ORDER BY side", (code,),
        ).fetchall()}


@router.post("/bags/{code}/edges", status_code=201)
def new_track(code: str, form: TrackForm, _user=Depends(allow("operator"))):
    with transaction() as conn:
        return register(conn, code, form)


@router.get("/edges/{ref}/marks")
def original_marks(ref: str, _user=Depends(allow())):
    with transaction() as conn:
        return {**track(conn, ref), "marks": marks(conn, ref)}


@router.post("/edges/{ref}/marks", status_code=201)
def measure(ref: str, form: FoldPoint, _user=Depends(allow("operator"))):
    with transaction() as conn:
        return record(conn, ref, form)


@router.post("/edges/{ref}/inspect", status_code=202)
def queue(ref: str, _user=Depends(allow("operator"))):
    with transaction() as conn:
        track(conn, ref)
        return enqueue(conn, "detect_local_fold_shift", {"ref": ref})


@router.get("/edges/{ref}/inspect")
def diagnose(ref: str, _user=Depends(allow())):
    with transaction() as conn:
        return inspection(conn, ref)


@router.get("/edges/{ref}/baselines")
def baseline_history(ref: str, _user=Depends(allow())):
    with transaction() as conn:
        track(conn, ref)
        return {"track_ref": ref, "baselines": list_for_track(conn, ref)}
