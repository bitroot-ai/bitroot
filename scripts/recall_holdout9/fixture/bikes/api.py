"""The rider app's API."""

from bikes.inputs import clean_note
from bikes.repairs import report_broken


def post_report(conn, body: dict) -> dict:
    report_broken(conn, body["bike"], clean_note(body["note"]))
    return {"ok": True}
