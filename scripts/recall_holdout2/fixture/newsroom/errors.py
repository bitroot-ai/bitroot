"""Errors that the web layer turns into responses."""


class NewsroomError(Exception):
    status = 400


class NotFound(NewsroomError):
    status = 404


class NotAllowed(NewsroomError):
    status = 403
