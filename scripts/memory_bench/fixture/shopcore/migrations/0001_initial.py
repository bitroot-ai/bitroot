def up(schema: dict) -> None:
    schema["orders"] = {
        "id": "text primary key",
        "customer_email": "text",
        "total_cents": "integer",
        "status": "text",
    }
    schema["customers"] = {"id": "text primary key", "email": "text unique"}
