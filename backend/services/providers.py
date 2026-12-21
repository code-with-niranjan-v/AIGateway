import re
from pathlib import Path

import httpx
from fastapi import HTTPException

from backend.services.audit import audit
from backend.storage import db


def connections():
    # Use a short-lived management session. Never expose connection objects to the UI.
    try:
        password = Path(".local/router-password").read_text().strip()
        with httpx.Client(
            base_url="http://127.0.0.1:20128", timeout=10, trust_env=False
        ) as client:
            client.post(
                "/api/auth/login", json={"password": password}
            ).raise_for_status()
            response = client.get("/api/providers")
            response.raise_for_status()
            rows = response.json()["connections"]
            if not isinstance(rows, list):
                raise ValueError
            names = set()
            for row in rows:
                name = row["provider"]
                if not isinstance(name, str) or not re.fullmatch(
                    r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,199}", name
                ):
                    raise ValueError
                names.add(name)
            return names
    except (OSError, httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(
            502,
            "Provider refresh failed. Check OmniRoute and .local/router-password. Saved access settings were kept.",
        ) from None


def sync():
    names = connections()
    with db() as c:
        # Built-in entries retain their existing policy across upgrades.
        c.execute(
            """UPDATE gateway_providers SET enabled=false,connected=false
            WHERE provider NOT IN ('openai','bedrock') AND NOT (provider=ANY(%s)) AND connected""",
            (list(names),),
        )
        for name in sorted(names):
            c.execute(
                """INSERT INTO gateway_providers(provider) VALUES(%s)
                ON CONFLICT(provider) DO UPDATE SET connected=true WHERE NOT gateway_providers.connected""",
                (name,),
            )
    return {"count": len(names)}


def require_enabled(c, provider):
    row = c.execute(
        "SELECT enabled,connected FROM gateway_providers WHERE provider=%s FOR SHARE",
        (provider,),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Unknown provider")
    if not row["enabled"] or not row["connected"]:
        raise HTTPException(403, "Enable this provider in Providers first")


def configure(provider, enabled):
    with db() as c:
        if not c.execute(
            "UPDATE gateway_providers SET enabled=%s WHERE provider=%s AND connected",
            (enabled, provider),
        ).rowcount:
            raise HTTPException(404, "Provider unavailable. Refresh Providers.")
        if provider == "bedrock":
            c.execute("UPDATE preferences SET bedrock=%s", (enabled,))
        audit(c, "Enabled provider" if enabled else "Disabled provider", provider)
    return {"updated": True}
