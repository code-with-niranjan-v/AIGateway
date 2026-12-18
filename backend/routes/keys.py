from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from backend.models.key_create import KeyCreate
from backend.models.key_update import KeyUpdate
from backend.services import keys
from backend.services.auth import admin

router = APIRouter(prefix="/api/keys", dependencies=[Depends(admin)])


@router.post("")
def issue(data: KeyCreate):
    return JSONResponse(keys.issue(data), headers={"Cache-Control": "no-store"})


@router.put("/{key_id}")
def update(key_id: int, data: KeyUpdate):
    return keys.update(key_id, data)


@router.post("/{key_id}/rotate")
def rotate(key_id: int, version: int):
    return JSONResponse(
        keys.rotate(key_id, version), headers={"Cache-Control": "no-store"}
    )


@router.delete("/{key_id}")
def revoke(key_id: int, version: int | None = None):
    return keys.revoke(key_id, version)
