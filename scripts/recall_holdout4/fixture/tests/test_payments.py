from gym import payments


def test_charge_returns_id():
    assert payments.charge(7, 4900, "renew monthly").startswith("ch_")
