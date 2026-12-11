"""Dosage units and conversions between them."""

FACTORS = {("ml", "l"): 0.001, ("mg", "g"): 0.001}


def convert(quantity: float, unit: str, to: str) -> float:
    if unit == to:
        return quantity
    return quantity * FACTORS[(unit, to)]
