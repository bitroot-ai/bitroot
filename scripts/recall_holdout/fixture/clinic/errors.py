"""Errors the API turns into responses."""


class ClinicError(Exception):
    status = 400


class NotFound(ClinicError):
    status = 404


class Conflict(ClinicError):
    status = 409


class Forbidden(ClinicError):
    status = 403
