import secrets
from pathlib import Path

from fastapi import Depends, HTTPException, Request

admin_token = Path(".local/admin").read_text().strip()


def bearer(request: Request):
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer ") or not auth[7:]:
        raise HTTPException(401, "Bearer key required")
    return auth[7:]


def admin(token=Depends(bearer)):
    if not secrets.compare_digest(token.encode(), admin_token.encode()):
        raise HTTPException(401, "Invalid admin token")


manage = [Depends(admin)]
