"""Member accounts."""


def member(conn, member_id: str):
    return conn.execute("SELECT name, email, phone FROM members WHERE id = ?", (member_id,)).fetchone()
