from fastapi.encoders import jsonable_encoder
from core.errors import DomainError
from domain.inspections import benchmark


def run(conn, kind, payload):
    if kind != "detect_local_fold_shift":
        raise DomainError(400, "Worker action is unavailable")
    return jsonable_encoder(benchmark(conn, payload["ref"]))
