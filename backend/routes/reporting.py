from fastapi import APIRouter, Depends, Response

from backend.services.auth import admin
from backend.services.reporting import state

router = APIRouter()


@router.get("/api/state", dependencies=[Depends(admin)])
def overview(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return state()
