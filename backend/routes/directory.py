from fastapi import APIRouter, Depends

from backend.models.member import Member
from backend.models.team import Team
from backend.services.auth import admin
from backend.services.directory import create

router = APIRouter(prefix="/api", dependencies=[Depends(admin)])


@router.post("/teams")
def team(data: Team):
    return create(data)


@router.post("/members")
def member(data: Member):
    return create(data)
