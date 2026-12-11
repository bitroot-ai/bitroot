def test_empty_basket_totals_zero(conn):
    from nursery.till import Basket

    assert Basket(conn).total() == 0
