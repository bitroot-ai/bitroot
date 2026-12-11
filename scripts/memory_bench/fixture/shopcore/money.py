def percent_of(amount_cents: int, basis_points: int) -> int:
    """basis_points: 1250 = 12.5%. Rounds half to even."""
    return round(amount_cents * basis_points / 10_000)


def format_cents(amount_cents: int, currency: str = "EUR") -> str:
    return f"{amount_cents // 100}.{amount_cents % 100:02d} {currency}"
