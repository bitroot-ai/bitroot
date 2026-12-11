"""Day, month and year passes."""


def active_pass(conn, member_id: str):
    return conn.execute("SELECT kind, ends FROM passes WHERE member = ?", (member_id,)).fetchone()
