from fastapi import APIRouter

from backend.models.key_create import KeyCreate
from backend.models.key_edit import KeyEdit
from backend.services import keys
from backend.services.auth import manage

router = APIRouter()


@router.post("/api/keys", dependencies=manage)
def issue(data: KeyCreate):
    return keys.issue(data)


@router.put("/api/keys/{key_id}", dependencies=manage)
def edit_key(key_id: int, data: KeyEdit):
    return keys.edit_key(key_id, data)


@router.delete("/api/keys/{key_id}", dependencies=manage)
def revoke(key_id: int):
    return keys.revoke(key_id)


@router.post("/api/keys/{key_id}/rotate", dependencies=manage)
def rotate(key_id: int, version: int):
    return keys.rotate(key_id, version)
