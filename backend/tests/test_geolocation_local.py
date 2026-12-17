"""Tests for C6 — local MaxMind geolocation (fix-tranche-5, S1-S6).

The MaxMind reader is faked by monkeypatching the module-level reader state,
so no real .mmdb file is needed and no test touches the network: the fixture
records below mimic the GeoLite2-City dictionary shape. The suite runs against
a venv that has maxminddb installed, so no test is skipped.
"""

import asyncio
import logging
from pathlib import Path

import pytest

import app.services.geolocation as geo

GEO_SRC = Path(__file__).resolve().parents[1] / "app" / "services" / "geolocation.py"


def run(coro):
    """Run a coroutine to completion (works with or without pytest-asyncio)."""
    return asyncio.run(coro)


class FakeReader:
    """Stands in for maxminddb.open_database(): records keyed by IP string."""

    def __init__(self, records):
        self.records = records
        self.calls = []

    def get(self, ip):
        self.calls.append(ip)
        return self.records.get(ip)


# Synthetic GeoLite2-City-shaped records (never a real database download).
RECORD_A = {
    'country': {'iso_code': 'US', 'names': {'en': 'United States'}},
    'subdivisions': [{'iso_code': 'IL', 'names': {'en': 'Illinois'}}],
    'city': {'names': {'en': 'Chicago'}},
    'location': {
        'latitude': 41.8781,
        'longitude': -87.6298,
        'time_zone': 'America/Chicago',
    },
}
RECORD_B = {
    'country': {'iso_code': 'DE', 'names': {'en': 'Germany'}},
    'subdivisions': [{'iso_code': 'BE', 'names': {'en': 'Berlin'}}],
    'city': {'names': {'en': 'Berlin'}},
    'location': {
        'latitude': 52.52,
        'longitude': 13.405,
        'time_zone': 'Europe/Berlin',
    },
}


@pytest.fixture
def geo_state(monkeypatch, tmp_path):
    """Isolated geolocation module state: tmp cache file, empty cache, no reader."""
    monkeypatch.setattr(geo, 'CACHE_FILE', str(tmp_path / 'geo_cache.json'))
    monkeypatch.setattr(geo, '_cache', {})
    monkeypatch.setattr(geo, '_cache_loaded', True)
    monkeypatch.setattr(geo, '_cache_write_failed_logged', False)
    monkeypatch.setattr(geo, '_reader', None)
    monkeypatch.setattr(geo, '_reader_ready', False)
    monkeypatch.setattr(geo, '_geo_disabled_reason', None)
    monkeypatch.setattr(geo, '_geo_warning_emitted', False)
    return geo


def inject_reader(monkeypatch, geo_mod, records):
    """Inject a fake reader as if the local database had been opened."""
    fake = FakeReader(records)
    monkeypatch.setattr(geo_mod, '_reader', fake)
    monkeypatch.setattr(geo_mod, '_reader_ready', True)
    return fake


# --- S6 (1): fake reader -> mapped dict with the expected keys ---------------


def test_fake_reader_maps_expected_keys(monkeypatch, geo_state):
    fake = inject_reader(monkeypatch, geo_state, {'8.8.8.8': RECORD_A})

    result = run(geo_state.get_geo('8.8.8.8:1194'))

    assert fake.calls == ['8.8.8.8']
    assert result['status'] == 'success'
    # Fields the UI chain reads (status.py -> Location -> frontend)
    assert result['city'] == 'Chicago'
    assert result['region'] == 'IL'
    assert result['regionName'] == 'Illinois'
    assert result['country'] == 'United States'
    assert result['lat'] == 41.8781
    assert result['lon'] == -87.6298
    assert result['isp'] is None  # not in the City database
    # S2 minimum set
    assert result['ip'] == '8.8.8.8'
    assert result['query'] == '8.8.8.8'
    assert result['country_code'] == 'US'
    assert result['timezone'] == 'America/Chicago'
    assert result['org'] is None
    assert result['cached'] is False
    # Exact key contract: nothing else leaks into the response
    assert set(result.keys()) == {
        'status', 'ip', 'query', 'country', 'country_code', 'region',
        'regionName', 'city', 'lat', 'lon', 'timezone', 'isp', 'org', 'cached',
    }

    # Cache + TTL semantics preserved: second call is a cache hit, no lookup.
    second = run(geo_state.get_geo('8.8.8.8:1194'))
    assert second['cached'] is True
    assert second['city'] == 'Chicago'
    assert fake.calls == ['8.8.8.8']  # no second reader call


# --- S6 (2): missing database -> None, no exception, ONE warning -------------


def test_missing_db_disables_once_without_raising(monkeypatch, geo_state, tmp_path, caplog):
    monkeypatch.setattr(geo_state.settings, 'geo_enabled', True)
    monkeypatch.setattr(
        geo_state.settings, 'geoip_db_path', str(tmp_path / 'missing.mmdb')
    )
    caplog.set_level(logging.WARNING, logger='app.services.geolocation')

    # Two lookups must not raise, must return None, must warn exactly once.
    assert run(geo_state.get_geo('8.8.8.8')) is None
    assert run(geo_state.get_geo('8.8.8.8')) is None

    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert 'missing.mmdb' in warnings[0].getMessage()
    assert geo_state._geo_disabled_reason is not None

    # The batch entry point behaves the same.
    assert run(geo_state.get_geo_many(['8.8.8.8', '1.1.1.1'])) == [None, None]


# --- S6 (3): GEO_ENABLED=false -> no lookup at all ---------------------------


def test_geo_enabled_false_skips_every_lookup(monkeypatch, geo_state):
    monkeypatch.setattr(geo_state.settings, 'geo_enabled', False)

    class NoOpen:
        def open_database(self, *args, **kwargs):
            raise AssertionError('open_database must not be called when GEO_ENABLED=false')

    monkeypatch.setattr(geo_state, 'maxminddb', NoOpen())

    assert run(geo_state.get_geo('8.8.8.8')) is None
    assert run(geo_state.get_geo_many(['8.8.8.8', '1.1.1.1'])) == [None, None]

    # The database was never opened and nothing was cached.
    assert geo_state._reader is None
    assert geo_state._geo_disabled_reason is not None
    assert geo_state._cache == {}


# --- S6 (4): private/reserved IP -> no lookup ---------------------------------


def test_private_ip_skips_lookup(monkeypatch, geo_state):
    fake = inject_reader(monkeypatch, geo_state, {})

    result = run(geo_state.get_geo('192.168.1.50:44344'))
    assert result['status'] == 'fail'
    assert result['message'] == 'private_range'
    assert result['ip'] == '192.168.1.50'

    loopback = run(geo_state.get_geo('127.0.0.1:5'))
    assert loopback['message'] == 'private_range'

    assert fake.calls == []
    assert '192.168.1.50' not in geo_state._cache


# --- S6 (5): get_geo_many preserves order and length -------------------------


def test_get_geo_many_preserves_order_and_length(monkeypatch, geo_state):
    fake = inject_reader(
        monkeypatch, geo_state, {'1.2.3.4': RECORD_A, '5.6.7.8': RECORD_B}
    )
    ips = ['1.2.3.4:1194', '192.168.0.5:1194', '5.6.7.8', '9.9.9.9']

    results = run(geo_state.get_geo_many(ips))

    assert len(results) == len(ips)
    assert [r['status'] for r in results] == ['success', 'fail', 'success', 'fail']
    assert results[0]['city'] == 'Chicago'
    assert results[0]['country_code'] == 'US'
    assert results[1]['message'] == 'private_range'
    assert results[2]['city'] == 'Berlin'
    assert results[2]['timezone'] == 'Europe/Berlin'
    assert results[3]['message'] == 'not_found'
    # Every uncached public IP went through the reader, in input order.
    assert fake.calls == ['1.2.3.4', '5.6.7.8', '9.9.9.9']


# --- S6 (6): no network references left in the module ------------------------


def test_module_has_no_network_references():
    source = GEO_SRC.read_text(encoding='utf-8')
    assert 'httpx' not in source
    assert 'http://' not in source
    assert 'ip-api' not in source


# --- Probes del verificador: DB corrupta y debug único al fallar la caché -----


def test_corrupt_db_disables_once_without_raising(monkeypatch, geo_state, tmp_path, caplog):
    corrupt_db = tmp_path / 'corrupt.mmdb'
    corrupt_db.write_bytes(b'not-a-valid-maxmind-database')
    monkeypatch.setattr(geo_state.settings, 'geo_enabled', True)
    monkeypatch.setattr(geo_state.settings, 'geoip_db_path', str(corrupt_db))
    caplog.set_level(logging.WARNING, logger='app.services.geolocation')

    assert run(geo_state.get_geo('8.8.8.8')) is None
    assert run(geo_state.get_geo('1.1.1.1')) is None

    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert 'corrupt.mmdb' in warnings[0].getMessage()


def test_cache_write_failure_logs_debug_at_most_once(monkeypatch, geo_state, tmp_path, caplog):
    inject_reader(monkeypatch, geo_state, {'8.8.8.8': RECORD_A, '1.1.1.1': RECORD_B})
    monkeypatch.setattr(
        geo_state, 'CACHE_FILE', str(tmp_path / 'missing_dir' / 'geo_cache.json')
    )
    caplog.set_level(logging.DEBUG, logger='app.services.geolocation')

    assert run(geo_state.get_geo('8.8.8.8'))['city'] == 'Chicago'
    assert run(geo_state.get_geo('1.1.1.1'))['city'] == 'Berlin'

    debug_msgs = [
        r for r in caplog.records
        if r.levelno == logging.DEBUG and 'Failed to write' in r.getMessage()
    ]
    assert len(debug_msgs) == 1
