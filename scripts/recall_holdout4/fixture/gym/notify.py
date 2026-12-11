"""Emails and text messages to members."""

from __future__ import annotations

from . import members

TEMPLATES = {"booked": "You're booked into {session}.", "place_free": "A place is free."}


def email(member_id: int, template: str, **values: object) -> None:
    member = members.find(member_id)
    _send(member["email"], TEMPLATES[template].format(**values))


def sms(member_id: int, text: str) -> None:
    member = members.find(member_id)
    if member["phone"]:
        _send(member["phone"], text)


def _send(to: str, text: str) -> None:
    print(f"send to {to}: {text}")
