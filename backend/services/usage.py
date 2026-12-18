def charge(c, key_id, tokens, cost):
    c.execute(
        "UPDATE access_keys SET used=used+%s, spent=spent+%s WHERE id=%s",
        (tokens, cost, key_id),
    )


def reserve(c, key, tokens, cost):
    charge(c, key["id"], tokens, cost)
    return c.execute(
        """INSERT INTO requests(key_id,model,status,tokens,cost)
    VALUES(%s,%s,'pending',%s,%s) RETURNING id""",
        (key["id"], key["model"], tokens, cost),
    ).fetchone()["id"]


def settle(c, request_id, status, tokens, cost):
    pending = c.execute(
        "SELECT * FROM requests WHERE id=%s AND status='pending' FOR UPDATE",
        (request_id,),
    ).fetchone()
    if pending:
        charge(c, pending["key_id"], tokens - pending["tokens"], cost - pending["cost"])
        c.execute(
            "UPDATE requests SET status=%s,tokens=%s,cost=%s WHERE id=%s",
            (status, tokens, cost, request_id),
        )
