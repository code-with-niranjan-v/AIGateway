from fastapi import APIRouter

from backend.models.preferences import Preferences
from backend.services import reporting
from backend.services.auth import manage

router = APIRouter()


@router.get("/api/state", dependencies=manage)
def state():
    return reporting.state()


@router.put("/api/preferences", dependencies=manage)
def preferences(data: Preferences):
    return reporting.save_preferences(data)
