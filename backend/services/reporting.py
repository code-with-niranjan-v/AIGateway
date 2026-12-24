from backend.models.settings import Settings
from backend.services.audit import audit
from backend.storage import db


def state():
    with db() as c:
        catalog = c.execute(
            "SELECT model,provider,ARRAY[input_rate,output_rate] AS rates FROM gateway_models ORDER BY id"
        ).fetchall()
        return dict(
            provider_access=c.execute(
                "SELECT provider,enabled,connected FROM gateway_providers ORDER BY id"
            ).fetchall(),
            teams=c.execute("SELECT * FROM teams ORDER BY name").fetchall(),
            members=c.execute("SELECT * FROM members ORDER BY name").fetchall(),
            keys=c.execute("""SELECT id,name,member,prefix,model,budget,quota,spent,used,active,version,dynamic_mode,min_output_tokens,allow_tools,max_tool_rounds,settings
                                      FROM access_keys ORDER BY id DESC""").fetchall(),
            preferences=c.execute(
                "SELECT bedrock,cents,quota,threshold FROM preferences"
            ).fetchone(),
            history=c.execute(
                "SELECT * FROM console_requests ORDER BY id DESC LIMIT 200"
            ).fetchall(),
            audit=c.execute(
                "SELECT * FROM console_audit_events ORDER BY id DESC LIMIT 200"
            ).fetchall(),
            daily=c.execute(
                """SELECT current_date - n AS day,coalesce(t.cost,0)::bigint AS cost
                FROM generate_series(0,29) AS n
                LEFT JOIN (
                    SELECT created_at::date AS day,sum(cost) AS cost FROM console_requests
                    WHERE created_at >= current_date-29 GROUP BY created_at::date
                ) t ON t.day=current_date-n ORDER BY n DESC"""
            ).fetchall(),
            catalog=catalog,
            models=[row["model"] for row in catalog],
            defaults=Settings(),
        )


def save_preferences(data):
    with db() as c:
        c.execute(
            "UPDATE preferences SET cents=%s,quota=%s,threshold=%s",
            (data.cents, data.quota, data.threshold),
        )
        audit(
            c,
            "Updated preferences",
            f"Budget {data.cents} cents, quota {data.quota}, threshold {data.threshold}%",
        )
    return {"updated": True}
