from datetime import UTC, datetime

import pytest

from clinic import appointments
from clinic.errors import Conflict


def test_double_booking_is_refused():
    start = datetime(2026, 3, 2, 9, 0, tzinfo=UTC)
    appointments.book("c1", "p1", "dr1", start, 20)
    with pytest.raises(Conflict):
        appointments.book("c1", "p2", "dr1", start, 15)
