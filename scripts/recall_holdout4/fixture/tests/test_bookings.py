from gym import bookings


def test_booking_needs_membership(monkeypatch):
    monkeypatch.setattr("gym.memberships.active_plan", lambda m: None)
    try:
        bookings.book(1, 1)
    except PermissionError:
        return
    raise AssertionError("booked without a membership")
