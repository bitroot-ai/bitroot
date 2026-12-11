import pytest

from depot import storage


@pytest.fixture(autouse=True)
def empty_tables():
    for table in storage.TABLES.values():
        table.clear()
    yield
