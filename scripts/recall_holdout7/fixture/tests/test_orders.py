from boxoffice import orders


def test_total_includes_one_booking_fee():
    order = orders.create_order("ana@example.com", event_id=1)
    orders.add_ticket(order["id"], seat_id=1, price=2000)
    orders.add_ticket(order["id"], seat_id=2, price=2000)
    assert orders.total(order["id"]) == 4000 + orders.BOOKING_FEE
