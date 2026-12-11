"""Printed plant labels."""

from nursery.plants import Plant


def label_text(plant: Plant) -> str:
    return f"{plant.common_name}\n{plant.botanical_name}\n£{plant.price_pence / 100:.2f}"
