from pay import tax


def test_no_ni_below_threshold():
    assert tax.national_insurance(100_000) == 0
