"""The audit trail staff actions are written to."""


def record(conn, who: str, action: str) -> None:
    conn.execute("INSERT INTO audit (who, action) VALUES (?, ?)", (who, action))
