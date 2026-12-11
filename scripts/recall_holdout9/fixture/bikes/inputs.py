"""Checks for anything a rider sends from the app."""


class BadInput(ValueError):
    pass


def clean_note(value: str) -> str:
    value = value.strip()
    if len(value) > 500:
        raise BadInput("too long")
    return value
