"""What a ride costs."""

UNLOCK = 100
PER_MINUTE = 15


def fare_for(minutes: int) -> int:
    return UNLOCK + PER_MINUTE * minutes
