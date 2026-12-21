def audit(c, action, target):
    c.execute(
        "INSERT INTO console_audit_events(action,target) VALUES(%s,%s)",
        (action, str(target)),
    )
