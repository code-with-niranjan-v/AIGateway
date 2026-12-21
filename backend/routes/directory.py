from fastapi import APIRouter

from backend.models.member import Member
from backend.models.team import Team
from backend.services import directory
from backend.services.auth import manage

router = APIRouter()


@router.post("/api/teams", dependencies=manage)
def team(data: Team):
    return directory.team(data)


@router.post("/api/members", dependencies=manage)
def member(data: Member):
    return directory.member(data)
