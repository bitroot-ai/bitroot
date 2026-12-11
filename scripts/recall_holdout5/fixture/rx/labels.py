"""Dispensing labels."""

from . import db


def warnings_for(product: str) -> list[str]:
    return [r["text"] for r in db.fetch(
        "SELECT text FROM cautionary_warnings WHERE product = ? ORDER BY number", product)]


def label_text(patient_name: str, product: str, directions: str) -> list[str]:
    lines = [patient_name, product, directions]
    lines += warnings_for(product)
    lines.append("Keep out of the reach and sight of children")
    return lines


def print_label(lines: list[str], printer: str) -> None:
    db.execute("INSERT INTO print_queue (printer, body) VALUES (?, ?)", printer, "\n".join(lines))
