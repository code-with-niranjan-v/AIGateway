def audit(c, action, target):
    c.execute(
        "INSERT INTO audit_events(action,target) VALUES(%s,%s)", (action, str(target))
    )
