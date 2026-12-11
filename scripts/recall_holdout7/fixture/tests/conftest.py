import pytest

from boxoffice import db


@pytest.fixture(autouse=True)
def clean_db():
    db.reset()
    yield
