"""geolocation.py

Local MaxMind database (.mmdb) IP geolocation with an on-disk cache,
thread-safety and TTL support.

No network access: client IPs are resolved against a local GeoLite2
database and never leave the host.

Public API:
  get_geo(ip, force_refresh=False, ttl=86400) -> dict | None
  get_geo_many(ips, force_refresh=False, ttl=86400) -> list[dict | None]
  cleanup_expired_cache(max_age_seconds=..., max_entries=...) -> int

The module accepts IPs in the form "ip" or "ip:port" and normalizes them.
Cache is persisted to `geo_cache.json` in the same directory to survive
restarts.

The returned dict keeps the keys consumed by the API layer and the frontend:
status, ip/query, country, country_code, region, regionName, city, lat, lon,
timezone, isp, org. Fields the GeoLite2-City database does not carry (isp,
org) are null.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import os
import threading
import time
from typing import Dict, List, Optional

try:
    import maxminddb
except ImportError:  # pragma: no cover - maxminddb is a pinned requirement
    maxminddb = None

from app.config import settings

logger = logging.getLogger(__name__)

# RFC1918 + reserved ranges — no point resolving these locally
PRIVATE_NETWORKS = [
    ipaddress.ip_network('10.0.0.0/8'),
    ipaddress.ip_network('172.16.0.0/12'),
    ipaddress.ip_network('192.168.0.0/16'),
    ipaddress.ip_network('127.0.0.0/8'),
    ipaddress.ip_network('100.64.0.0/10'),      # CGNAT
    ipaddress.ip_network('169.254.0.0/16'),      # Link-local
]

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_FILE = os.path.join(HERE, 'geo_cache.json')
DEFAULT_TTL = 24 * 3600  # 24 hours

# --- Local MaxMind reader state -------------------------------------------
# Module-level so tests can inject a fake reader via monkeypatch, without
# touching maxminddb at call time. The reader is opened lazily, exactly once;
# a missing database (or a missing maxminddb package) disables geolocation
# with a single warning. There is no network fallback.
_reader: Optional[object] = None
_reader_ready = False
_geo_disabled_reason: Optional[str] = None
_geo_warning_emitted = False
_state_lock = threading.Lock()

_cache_lock = threading.Lock()
_cache: Dict[str, Dict] = {}
_cache_loaded = False
_cache_write_failed_logged = False


def _load_cache() -> None:
    global _cache
    try:
        if os.path.exists(CACHE_FILE):
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                raw = json.load(f)
                # Expecting format { ip: { 'ts': <int>, 'data': { ... } } }
                if isinstance(raw, dict):
                    _cache = raw
    except Exception:
        # On any problem, ignore and start with empty cache
        _cache = {}


def _ensure_cache_loaded() -> None:
    """Load the on-disk cache exactly once before the first use of `_cache`.

    Thread-safe via `_cache_lock` (checked-and-set flag). `_load_cache()`
    does not acquire the lock itself, so the lock is taken exactly once here
    and never nested (threading.Lock is not re-entrant).
    """
    global _cache_loaded
    with _cache_lock:
        if not _cache_loaded:
            _load_cache()
            _cache_loaded = True


def _save_cache() -> None:
    global _cache_write_failed_logged
    try:
        with open(CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(_cache, f, ensure_ascii=False, indent=2)
    except Exception:
        # Best-effort persistence; log once, not on every request.
        if not _cache_write_failed_logged:
            logger.debug(
                "Failed to write the geolocation cache file '%s'; "
                "continuing without cache persistence", CACHE_FILE
            )
            _cache_write_failed_logged = True


def _normalize_ip(ip: str) -> str:
    """Strip optional port from ip:port and whitespace."""
    if not ip:
        return ip
    ip = str(ip).strip()
    # If it's IPv6 with port like [::1]:1234, remove the brackets/port
    if ip.startswith('[') and ']:' in ip:
        return ip.split(']')[0].lstrip('[')
    # Otherwise split on last ':' but be careful with IPv6 (contains many ':')
    if ':' in ip and ip.count(':') == 1:
        return ip.split(':')[0]
    # For IPv6 without port, return as-is
    return ip


def _is_private_ip(ip: str) -> bool:
    """Check if IP falls in a private/reserved range — skip the lookup."""
    try:
        addr = ipaddress.ip_address(ip)
        return any(addr in net for net in PRIVATE_NETWORKS)
    except ValueError:
        return False


def _disable_geo(reason: str, warn: bool = True) -> None:
    """Disable geolocation for the process, warning at most once."""
    global _geo_disabled_reason, _geo_warning_emitted
    _geo_disabled_reason = reason
    if warn and not _geo_warning_emitted:
        logger.warning("Geolocation disabled: %s", reason)
        _geo_warning_emitted = True


def _init_reader() -> None:
    """Open the local MaxMind database once, or disable geolocation.

    Never raises and never falls back to the network: a missing database, an
    unreadable file or a missing maxminddb package only disable lookups (with
    a single warning). An explicit GEO_ENABLED=false disables silently.
    """
    global _reader, _reader_ready
    if _reader_ready or _geo_disabled_reason:
        return
    with _state_lock:
        if _reader_ready or _geo_disabled_reason:
            return
        if not settings.geo_enabled:
            _disable_geo("GEO_ENABLED is false", warn=False)
            return
        if maxminddb is None:
            _disable_geo("maxminddb package is not installed")
            return
        db_path = settings.geoip_db_path
        if not db_path or not os.path.isfile(db_path):
            _disable_geo(
                f"MaxMind database not found at '{db_path}'. Set GEOIP_DB_PATH "
                "or mount the GeoLite2 database to enable geolocation."
            )
            return
        try:
            _reader = maxminddb.open_database(db_path)
        except Exception as e:
            _disable_geo(f"MaxMind database '{db_path}' could not be opened: {e}")
            return
        _reader_ready = True
        logger.info("Geolocation enabled: local MaxMind database '%s'", db_path)


def _map_record(ip: str, record: Optional[Dict]) -> Dict:
    """Map a GeoLite2 record to the dict keys the API and UI consume."""
    if not isinstance(record, dict):
        return {'status': 'fail', 'message': 'not_found', 'ip': ip}

    country = record.get('country') or {}
    country_names = country.get('names') or {}
    subdivisions = record.get('subdivisions') or []
    # GeoLite2 lists subdivisions from least to most specific.
    subdivision = subdivisions[-1] if subdivisions else {}
    subdivision_names = subdivision.get('names') or {}
    city_names = (record.get('city') or {}).get('names') or {}
    location = record.get('location') or {}

    return {
        'status': 'success',
        'ip': ip,
        'query': ip,
        'country': country_names.get('en'),
        'country_code': country.get('iso_code'),
        'region': subdivision.get('iso_code'),
        'regionName': subdivision_names.get('en'),
        'city': city_names.get('en'),
        'lat': location.get('latitude'),
        'lon': location.get('longitude'),
        'timezone': location.get('time_zone'),
        # Not carried by the GeoLite2-City database.
        'isp': None,
        'org': None,
    }


def _lookup(ip_norm: str) -> Dict:
    """Resolve one normalized IP against the local reader; never raises."""
    try:
        record = _reader.get(ip_norm)
    except ValueError:
        return {'status': 'fail', 'message': 'invalid_ip', 'ip': ip_norm}
    except Exception as e:
        logger.debug("MaxMind lookup failed for '%s': %s", ip_norm, e)
        return {'status': 'fail', 'message': 'lookup_error', 'ip': ip_norm}
    return _map_record(ip_norm, record)


async def get_geo(ip: str, force_refresh: bool = False, ttl: int = DEFAULT_TTL) -> Optional[Dict]:
    """Return geo data for `ip` (accepts ip or ip:port).

    Returned dict contains the mapped MaxMind fields plus a 'cached' boolean.
    Returns None when geolocation is disabled (GEO_ENABLED=false, or the
    local database is missing/unreadable). Private/reserved IPs return a dict
    with status='fail' and message='private_range'.
    """
    if not ip:
        return None

    ip_norm = _normalize_ip(ip)

    # Private IP check — return early without a lookup
    if _is_private_ip(ip_norm):
        return {'status': 'fail', 'message': 'private_range', 'ip': ip_norm}

    _init_reader()
    if not _reader_ready or _reader is None:
        return None

    now = int(time.time())

    # Lazy-load the on-disk cache before the first read of _cache
    _ensure_cache_loaded()

    with _cache_lock:
        entry = _cache.get(ip_norm)
        if entry and not force_refresh and now - entry.get('ts', 0) <= ttl:
            data = entry.get('data', {}).copy()
            data['cached'] = True
            return data

    data = _lookup(ip_norm)

    # Save to cache (including 'fail' responses) with timestamp.
    with _cache_lock:
        _cache[ip_norm] = {'ts': now, 'data': data}

    # Persist in executor to avoid blocking the event loop
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, _save_cache)

    data = data.copy()
    data['cached'] = False
    return data


async def get_geo_many(ips: List[str], force_refresh: bool = False, ttl: int = DEFAULT_TTL) -> List[Optional[Dict]]:
    """Return geo data for a list of IPs, resolving uncached IPs locally.

    Returns results in the same order and with the same length as the input
    list. Private/reserved IPs yield a status='fail' entry; when geolocation
    is disabled, every public IP yields None.
    """
    if not ips:
        return []

    now = int(time.time())
    results: List[Optional[Dict]] = []
    normalized = [_normalize_ip(ip) if ip else ip for ip in ips]

    _init_reader()
    geo_active = _reader_ready and _reader is not None

    # Lazy-load the on-disk cache before the first read of _cache
    _ensure_cache_loaded()

    # Phase 1: private IP filter + cache check
    uncached: List[tuple] = []  # (result index, normalized ip)
    with _cache_lock:
        for idx, ip_norm in enumerate(normalized):
            if not ip_norm or _is_private_ip(ip_norm):
                results.append({'status': 'fail', 'message': 'private_range', 'ip': ip_norm or ips[idx]})
                continue

            if not geo_active:
                results.append(None)
                continue

            entry = _cache.get(ip_norm)
            if entry and not force_refresh and now - entry.get('ts', 0) <= ttl:
                data = entry.get('data', {}).copy()
                data['cached'] = True
                results.append(data)
                continue

            # Cache miss, expired, or forced refresh — queue for lookup
            uncached.append((idx, ip_norm))
            results.append(None)  # placeholder

    # Phase 2: resolve all uncached IPs and fill the placeholders
    if uncached:
        now = int(time.time())
        with _cache_lock:
            for idx, ip_norm in uncached:
                data = _lookup(ip_norm)
                _cache[ip_norm] = {'ts': now, 'data': data}
                result_data = data.copy()
                result_data['cached'] = False
                results[idx] = result_data

        # Persist cache asynchronously
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, _save_cache)

    return results


def cleanup_expired_cache(max_age_seconds: int = DEFAULT_TTL, max_entries: int = 10000) -> int:
    """Remove expired entries from cache and limit total entries.

    Args:
        max_age_seconds: Maximum age of cache entries to keep
        max_entries: Maximum number of entries to keep (keeps most recent)

    Returns:
        Number of entries removed
    """
    # Lazy-load the on-disk cache before the first read of _cache
    _ensure_cache_loaded()

    now = int(time.time())
    removed_count = 0

    with _cache_lock:
        # Remove expired entries
        expired_keys = [ip for ip, entry in _cache.items() if now - entry.get('ts', 0) > max_age_seconds]
        for key in expired_keys:
            del _cache[key]
            removed_count += 1

        # If still too many entries, remove oldest ones
        if len(_cache) > max_entries:
            sorted_entries = sorted(_cache.items(), key=lambda x: x[1].get('ts', 0))
            to_remove = len(_cache) - max_entries
            for i in range(to_remove):
                del _cache[sorted_entries[i][0]]
                removed_count += 1

        # Save updated cache
        try:
            _save_cache()
        except Exception:
            pass

    if removed_count > 0:
        logger.info(f"Geolocation cache cleanup: removed {removed_count} entries")

    return removed_count


if __name__ == '__main__':
    # Small manual test when run as a script
    import argparse

    parser = argparse.ArgumentParser(description='Test geolocation module')
    parser.add_argument('ips', nargs='*', help='IPs to query (can be ip:port)')
    parser.add_argument('--force', action='store_true', help='Force refresh ignoring cache')
    args = parser.parse_args()
    if not args.ips:
        logger.info('Provide one or more IPs (example: 1.1.1.1 or 1.1.1.1:12345)')
    else:
        async def _run():
            res = await get_geo_many(args.ips, force_refresh=args.force)
            logger.info(json.dumps(res, indent=2, ensure_ascii=False))
        asyncio.run(_run())
