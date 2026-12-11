"""Errors the API turns into responses."""


class NotFound(Exception):
    """An unknown parcel, driver, route or return (404)."""


class Refused(Exception):
    """The action is not allowed for this user or this parcel (403/409)."""
