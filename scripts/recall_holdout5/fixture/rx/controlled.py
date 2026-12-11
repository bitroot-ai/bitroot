"""The controlled drugs register."""

from . import clock, db


def balance(drug: str, strength: str, branch: str) -> int:
    rows = db.fetch(
        "SELECT balance FROM cd_register WHERE drug = ? AND strength = ? AND branch = ? "
        "ORDER BY id DESC LIMIT 1", drug, strength, branch)
    return int(rows[0]["balance"]) if rows else 0


def is_controlled(product: str) -> bool:
    return bool(db.fetch("SELECT 1 FROM controlled_products WHERE product = ?", product))


def enter(drug: str, strength: str, branch: str, change: int, who: str, ref: str) -> None:
    new_balance = balance(drug, strength, branch) + change
    db.execute(
        "INSERT INTO cd_register (drug, strength, branch, change, balance, who, ref, at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        drug, strength, branch, change, new_balance, who, ref, clock.now().isoformat(),
    )
