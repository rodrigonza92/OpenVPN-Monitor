"""C7 (tranche 2): the CSV export must neutralize formula injection.

A VPN user controls their certificate Common Name, so any exported cell
starting with ``=``, ``+``, ``-``, ``@``, a tab or a carriage return must be
prefixed with ``'`` so spreadsheet applications treat it as text.
"""

import csv as csv_module
import io
import sqlite3

import pytest

import app.database
from app.database import init_database
from app.services.connection_log_service import _csv_safe, export_to_csv


@pytest.fixture
def log_db(tmp_path, monkeypatch):
    """A throwaway database reused through the app's own DDL and get_db."""
    db_path = tmp_path / "stats.db"
    monkeypatch.setattr(app.database, "DB_PATH", db_path)
    init_database()

    conn = sqlite3.connect(db_path)
    try:
        yield conn
    finally:
        conn.close()


_INSERT = """
    INSERT INTO connection_log
        (common_name, real_address, virtual_address, connected_since,
         connected_since_ts, bytes_received, bytes_sent)
    VALUES (?, ?, ?, ?, ?, ?, ?)
"""


def _insert(conn, common_name, real_address, cn_ts):
    conn.execute(
        _INSERT,
        (common_name, real_address, "10.8.0.5", "2026-01-01 10:00:00",
         cn_ts, 1024, 2048),
    )
    conn.commit()


def _cells(export):
    assert export, "export must produce data for the inserted rows"
    rows = list(csv_module.reader(io.StringIO(export)))
    header = rows[0]
    return header, {row[header.index("common_name")]: row for row in rows[1:]}


def test_csv_safe_prefixes_every_formula_character():
    for prefix in ("=1+1", "+1", "-1", "@SUM(A1)", "\tx", "\rx"):
        assert _csv_safe(prefix) == "'" + prefix


def test_csv_safe_leaves_safe_values_alone():
    assert _csv_safe("alice-laptop") == "alice-laptop"
    assert _csv_safe("") == ""
    # Non-strings (numeric ids, byte counters, None) pass through unchanged.
    assert _csv_safe(42) == 42
    assert _csv_safe(None) is None


def test_export_neutralizes_formula_common_name(log_db):
    _insert(log_db, "=1+1", "203.0.113.9:1194", 1767267600)

    header, by_name = _cells(export_to_csv())
    row = by_name["'=1+1"]
    assert row[header.index("common_name")] == "'=1+1"


def test_export_neutralizes_formula_real_address(log_db):
    _insert(log_db, "alice-laptop", "-cmd|'/c calc'!A1", 1767267601)

    header, by_name = _cells(export_to_csv())
    row = by_name["alice-laptop"]
    assert row[header.index("real_address")] == "'-cmd|'/c calc'!A1"


def test_export_keeps_normal_values_and_numeric_columns(log_db):
    _insert(log_db, "alice-laptop", "203.0.113.9:1194", 1767267602)

    header, by_name = _cells(export_to_csv())
    row = by_name["alice-laptop"]
    assert row[header.index("common_name")] == "alice-laptop"
    assert row[header.index("real_address")] == "203.0.113.9:1194"

    for column in ("id", "bytes_received", "bytes_sent"):
        cell = row[header.index(column)]
        assert not cell.startswith("'")
        int(cell)  # must still parse as a number
