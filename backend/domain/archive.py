from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from core.errors import DomainError

Side = Literal["left", "right", "top", "bottom"]


class TrackForm(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    ref: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,28}$")
    side: Side


def bag(conn, code):
    item = conn.execute("SELECT * FROM map_bags WHERE code=%s", (code,)).fetchone()
    if item is None:
        raise DomainError(404, "Map archive envelope not found")
    return item


def track(conn, ref, lock=False):
    query = "SELECT * FROM edge_tracks WHERE ref=%s"
    row = conn.execute(query + (" FOR UPDATE" if lock else ""), (ref,)).fetchone()
    if row is None:
        raise DomainError(404, "Envelope fold track not found")
    return row


def register(conn, code, form):
    bag(conn, code)
    return conn.execute(
        "INSERT INTO edge_tracks (ref,bag_code,side) VALUES (%s,%s,%s) RETURNING *",
        (form.ref, code, form.side),
    ).fetchone()
