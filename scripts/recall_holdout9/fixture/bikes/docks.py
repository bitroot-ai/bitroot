"""Docking stations and the bikes locked in them."""


class DockSlots:
    def __init__(self, conn):
        self.conn = conn

    def free(self, dock_id: str) -> int:
        return self.conn.execute("SELECT free FROM docks WHERE id = ?", (dock_id,)).fetchone()[0]

    def claim(self, dock_id: str) -> bool:
        cur = self.conn.execute(
            "UPDATE docks SET free = free - 1 WHERE id = ? AND free > 0", (dock_id,)
        )
        return cur.rowcount == 1
