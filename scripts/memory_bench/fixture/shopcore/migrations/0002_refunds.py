def up(schema: dict) -> None:
    schema["refunds"] = {
        "id": "text primary key",
        "order_id": "text references orders(id)",
        "amount_cents": "integer",
    }
