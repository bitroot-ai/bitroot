"""JSON API for partners: promoters' and listing sites' apps."""

from . import events

PAGE_SIZE = 50


def check_key(request: dict) -> None:
    if request.get("key") not in _partner_keys():
        raise PermissionError("unknown partner key")


def _partner_keys() -> set[str]:
    return set()


def list_events(request: dict) -> dict:
    check_key(request)
    page = int(request.get("page", 1))
    rows = events.upcoming(request["after"])
    chunk = rows[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
    return {"events": [_event_json(e) for e in chunk], "page": page}


def get_event(request: dict) -> dict:
    check_key(request)
    return _event_json(events.get(int(request["event_id"])))


def _event_json(event: dict) -> dict:
    return {"id": event["id"], "title": event["title"], "starts_at": event["starts_at"]}
