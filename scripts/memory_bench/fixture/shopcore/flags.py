_FLAGS: dict[str, bool] = {
    "order-history": True,
    "gift-cards": False,
}


def enabled(name: str) -> bool:
    return _FLAGS.get(name, False)
