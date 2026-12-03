from fastapi import APIRouter
from domain import archive_routes, press_routes

router = APIRouter()
router.include_router(archive_routes.router)
router.include_router(press_routes.router)
