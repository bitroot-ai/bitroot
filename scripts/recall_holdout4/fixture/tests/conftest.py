"""Shared fixtures: a fresh database per test."""

import pytest

from gym import db


@pytest.fixture(autouse=True)
def fresh_db(tmp_path):
    db._conn = None
    db.connect(str(tmp_path / "test.db"))
    yield
    db._conn = None
