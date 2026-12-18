from backend.storage import db

from .pricing import prices


def state():
    with db() as c:
        return dict(
            teams=c.execute("SELECT * FROM teams ORDER BY name").fetchall(),
            members=c.execute("SELECT * FROM members ORDER BY name").fetchall(),
            keys=c.execute("""SELECT id,member,prefix,name,model,budget,quota,spent,used,active,paused,version
                              FROM access_keys ORDER BY id DESC""").fetchall(),
            events=c.execute(
                "SELECT * FROM audit_events ORDER BY id DESC LIMIT 100"
            ).fetchall(),
            requests=c.execute(
                "SELECT * FROM requests ORDER BY id DESC LIMIT 100"
            ).fetchall(),
            models=list(prices),
        )
