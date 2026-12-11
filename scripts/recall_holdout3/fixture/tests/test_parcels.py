from depot import parcels

CLERK = {"name": "kim", "role": "clerk"}
HOME = {"country": "de", "postcode": "10115", "street": "Invalidenstr. 1"}


def test_create_books_the_parcel():
    parcel = parcels.create(CLERK, HOME, HOME, 1.2, [])
    assert parcel["status"] == "booked" and parcel["grams"] == 1200
