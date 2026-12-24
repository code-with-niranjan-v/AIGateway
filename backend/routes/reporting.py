from fastapi import APIRouter, HTTPException, Query, Response
from backend.storage import db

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


@router.get("/api/logs", dependencies=manage)
def logs(
    response: Response,
    before: int = Query(9223372036854775807, gt=0, le=9223372036854775807),
    failed: bool = False,
    q: str = Query("", max_length=100),
):
    response.headers["Cache-Control"] = "no-store"
    with db() as c:
        rows = c.execute(
            """SELECT l.id,l.created_at,l.request_id,l.key_id,l.model,l.provider,l.streamed,
        coalesce(k.name,k.prefix) AS key_name,m.name AS owner,
        coalesce(r.error_message,l.error) IS NOT NULL AS failed
        FROM console_chat_logs l JOIN access_keys k ON k.id=l.key_id JOIN members m ON m.id=k.member
        LEFT JOIN console_requests r ON r.id=l.request_id
        WHERE l.id < %s AND l.created_at >= now() - interval '7 days'
        AND (NOT %s OR coalesce(r.error_message,l.error) IS NOT NULL)
        AND strpos(lower(concat_ws(' ',l.model,l.provider,k.name,k.prefix,m.name,l.request_id)),lower(%s))>0
        ORDER BY l.id DESC LIMIT 51""",
            (before, failed, q),
        ).fetchall()
    return {"items": rows[:50], "more": len(rows) > 50}


@router.get("/api/logs/{log_id}", dependencies=manage)
def log_detail(response: Response, log_id: int):
    response.headers["Cache-Control"] = "no-store"
    with db() as c:
        row = c.execute(
            """SELECT l.*,r.upstream_status,r.error_message,r.tokens
        FROM console_chat_logs l LEFT JOIN console_requests r ON r.id=l.request_id
        WHERE l.id=%s AND l.created_at >= now() - interval '7 days'""",
            (log_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "Log expired or unavailable")
    return row
