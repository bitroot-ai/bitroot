"""Weekly reports for head office."""


def weekly_sales(conn, week: str) -> list[tuple]:
    return conn.execute("SELECT sku, SUM(qty) FROM sales WHERE week = ? GROUP BY sku", (week,)).fetchall()
