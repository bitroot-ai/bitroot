"""Initial schema."""

SQL = """
CREATE TABLE members (id INTEGER PRIMARY KEY, name TEXT, email TEXT, phone TEXT,
                      birth_date TEXT, deleted_at TEXT);
CREATE TABLE memberships (member_id INTEGER, plan TEXT, ends_on TEXT, frozen INTEGER,
                          frozen_weeks INTEGER);
CREATE TABLE sessions (id INTEGER PRIMARY KEY, studio_id INTEGER, name TEXT, starts_at TEXT,
                       capacity INTEGER, trainer_id INTEGER, minutes INTEGER, cancelled INTEGER);
CREATE TABLE bookings (member_id INTEGER, session_id INTEGER);
CREATE TABLE waitlist (id INTEGER PRIMARY KEY, session_id INTEGER, member_id INTEGER);
CREATE TABLE visits (id INTEGER PRIMARY KEY, member_id INTEGER, session_id INTEGER);
CREATE TABLE charges (id INTEGER PRIMARY KEY, member_id INTEGER, amount_cents INTEGER,
                      reason TEXT, created_at TEXT);
CREATE TABLE refunds (charge_id TEXT, amount_cents INTEGER);
CREATE TABLE qualifications (trainer_id INTEGER, class_name TEXT);
"""
