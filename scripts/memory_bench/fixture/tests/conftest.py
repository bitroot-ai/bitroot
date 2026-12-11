import pytest

from shopcore import db


@pytest.fixture(autouse=True)
def clean_db():
    for table in db.TABLES.values():
        table.clear()
    yield
