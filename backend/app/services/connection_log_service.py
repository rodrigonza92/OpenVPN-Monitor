"""Service for managing connection logs and session synchronization."""

import logging
import csv
import io
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

from app.database import get_db
from app.services import openvpn_service
from app.config import settings

logger = logging.getLogger(__name__)


# Characters that start a formula in Excel/LibreOffice. A leading tab or
# carriage return is included because spreadsheets treat those cells as
# formulas too.
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value):
    """Neutralize CSV formula injection in a cell value.

    Prefixes text starting with a formula character with ``'`` so
    spreadsheets open it as text instead of executing it. Non-string values
    (numeric ids, byte counters, None) are returned unchanged.

    Args:
        value: Cell value to sanitize.

    Returns:
        The sanitized cell value.
    """
    if not isinstance(value, str):
        return value
    if value and value[0] in _CSV_FORMULA_PREFIXES:
        return "'" + value
    return value


def parse_connection_data(status_data: str) -> List[dict]:
    """Parse CLIENT_LIST lines from 'status 2' command.

    Args:
        status_data: Raw response from OpenVPN management interface.

    Returns:
        List of dictionaries with connection data.
    """
    connections = []

    for line in status_data.splitlines():
        if line.startswith("CLIENT_LIST"):
            parts = line.split(",")
            try:
                # CLIENT_LIST format from OpenVPN status 2:
                # CLIENT_LIST,Common Name,Real Address,Virtual Address,,Bytes Received,Bytes Sent,Connected Since,Connected Since (ts),Username,Client ID,Peer ID
                # Note: parts[4] is an empty field (compatibility), parts[9] is the Username field
                common_name = parts[1]
                real_address = parts[2]
                virtual_address = parts[3]
                # parts[4] is empty (compatibility field)
                bytes_received = int(parts[5])
                bytes_sent = int(parts[6])
                connected_since = parts[7]  # Raw string for display
                connected_since_ts = int(parts[8])  # Unix timestamp for calculation
                username = parts[9] if len(parts) > 9 else None  # Username field

                # Diagnostic logging: Log when common_name is UNDEF or empty
                if common_name == "UNDEF" or not common_name:
                    logger.warning(
                        f"Client with UNDEF/empty common_name detected. "
                        f"Raw CLIENT_LIST line: {line}. "
                        f"Parts count: {len(parts)}. "
                        f"Common Name field (parts[1]): '{common_name}'. "
                        f"Username field (parts[9]): '{username}'."
                    )
                    # Skip clients with UNDEF common_name to avoid recording transient states
                    continue

                connections.append({
                    "common_name": common_name,
                    "real_address": real_address,
                    "virtual_address": virtual_address,
                    "bytes_received": bytes_received,
                    "bytes_sent": bytes_sent,
                    "connected_since": connected_since,
                    "connected_since_ts": connected_since_ts
                })
            except (IndexError, ValueError) as e:
                logger.warning(f"Failed to parse connection line: {line}, error: {e}")
                continue

    return connections


def insert_session(session_data: dict) -> Optional[int]:
    """Insert a new session into the connection_log table.

    If a session with the same common_name and connected_since_ts already exists
    (e.g., after container restart), this function will update the existing
    session instead of failing with a UNIQUE constraint error.

    Args:
        session_data: Dictionary with session information.

    Returns:
        The ID of the inserted/updated session, or None if operation failed.
    """
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO connection_log (
                    common_name, real_address, virtual_address,
                    connected_since, connected_since_ts,
                    bytes_received, bytes_sent
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                session_data["common_name"],
                session_data["real_address"],
                session_data["virtual_address"],
                session_data["connected_since"],
                session_data["connected_since_ts"],
                session_data["bytes_received"],
                session_data["bytes_sent"]
            ))
            return cursor.lastrowid
    except Exception as e:
        error_msg = str(e)
        # Check if this is a UNIQUE constraint violation
        if "UNIQUE constraint failed" in error_msg and "common_name" in error_msg and "connected_since_ts" in error_msg:
            # This session already exists - likely a reconnection after container restart
            logger.warning(
                f"Session already exists for {session_data['common_name']} "
                f"(connected at {session_data['connected_since_ts']}), updating instead..."
            )
            # Update the existing session: mark as active again and update traffic stats
            try:
                with get_db() as conn:
                    cursor = conn.cursor()
                    cursor.execute("""
                        UPDATE connection_log
                        SET real_address = ?,
                            virtual_address = ?,
                            bytes_received = ?,
                            bytes_sent = ?,
                            disconnected_at = NULL,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE common_name = ? AND connected_since_ts = ?
                    """, (
                        session_data["real_address"],
                        session_data["virtual_address"],
                        session_data["bytes_received"],
                        session_data["bytes_sent"],
                        session_data["common_name"],
                        session_data["connected_since_ts"]
                    ))
                    if cursor.rowcount > 0:
                        logger.info(
                            f"Successfully reactivated session: {session_data['common_name']} "
                            f"from {session_data['real_address']}"
                        )
                        # Get the ID of the updated session
                        cursor.execute("""
                            SELECT id FROM connection_log
                            WHERE common_name = ? AND connected_since_ts = ?
                        """, (session_data["common_name"], session_data["connected_since_ts"]))
                        row = cursor.fetchone()
                        return row["id"] if row else None
                    else:
                        logger.error(
                            f"Failed to reactivate session: {session_data['common_name']} "
                            f"- no matching record found"
                        )
                        return None
            except Exception as update_error:
                logger.error(f"Failed to update existing session: {update_error}")
                return None
        else:
            # This is a different error, log it as before
            logger.error(f"Failed to insert session: {e}")
            return None


def update_session(common_name: str, connected_since_ts: int,
                  bytes_received: int, bytes_sent: int) -> bool:
    """Update an existing session with new traffic stats.

    Args:
        common_name: Client common name.
        connected_since_ts: Connection start timestamp (Unix timestamp).
        bytes_received: Total bytes received.
        bytes_sent: Total bytes sent.

    Returns:
        True if update was successful, False otherwise.
    """
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE connection_log
                SET bytes_received = ?, bytes_sent = ?, updated_at = CURRENT_TIMESTAMP
                WHERE common_name = ? AND connected_since_ts = ? AND disconnected_at IS NULL
            """, (bytes_received, bytes_sent, common_name, connected_since_ts))
            return cursor.rowcount > 0
    except Exception as e:
        logger.error(f"Failed to update session: {e}")
        return False


def mark_session_disconnected(common_name: str, connected_since_ts: int) -> bool:
    """Mark a session as disconnected.

    Args:
        common_name: Client common name.
        connected_since_ts: Connection start timestamp (Unix timestamp).

    Returns:
        True if update was successful, False otherwise.
    """
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE connection_log
                SET disconnected_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                WHERE common_name = ? AND connected_since_ts = ? AND disconnected_at IS NULL
            """, (common_name, connected_since_ts))
            return cursor.rowcount > 0
    except Exception as e:
        logger.error(f"Failed to mark session as disconnected: {e}")
        return False


def get_active_sessions() -> List[dict]:
    """Get all active sessions from the database.

    Returns:
        List of active session dictionaries.
    """
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, common_name, real_address, virtual_address,
                       connected_since, connected_since_ts,
                       bytes_received, bytes_sent
                FROM connection_log
                WHERE disconnected_at IS NULL
            """)
            rows = cursor.fetchall()
            return [dict(row) for row in rows]
    except Exception as e:
        logger.error(f"Failed to get active sessions: {e}")
        return []


async def synchronize_sessions() -> bool:
    """Synchronize sessions with OpenVPN status.

    This function:
    1. Gets current status from OpenVPN
    2. Parses connection data
    3. Inserts new sessions
    4. Updates existing sessions with new traffic stats
    5. Marks disconnected sessions

    Returns:
        True if synchronization was successful, False otherwise.
    """
    try:
        # Get current status from OpenVPN
        status_data = openvpn_service.get_status()

        # Diagnostic: Check if status contains UNDEF clients
        if "UNDEF" in status_data:
            logger.warning(
                "UNDEF detected in OpenVPN status output. "
                "Extracting relevant lines for diagnosis..."
            )
            # Log all CLIENT_LIST lines that contain UNDEF
            for line in status_data.splitlines():
                if "CLIENT_LIST" in line and "UNDEF" in line:
                    logger.warning(f"UNDEF CLIENT_LIST line: {line}")

        current_connections = parse_connection_data(status_data)

        # Get active sessions from database
        active_sessions = get_active_sessions()

        # Create a set of (common_name, connected_since_ts) for current connections
        current_keys = {
            (conn["common_name"], conn["connected_since_ts"])
            for conn in current_connections
        }

        # Create a set of (common_name, connected_since_ts) for active sessions
        active_keys = {
            (session["common_name"], session["connected_since_ts"])
            for session in active_sessions
        }

        # Find new sessions (in current but not in active)
        new_sessions = [
            conn for conn in current_connections
            if (conn["common_name"], conn["connected_since_ts"]) not in active_keys
        ]

        # Find disconnected sessions (in active but not in current)
        disconnected_sessions = [
            session for session in active_sessions
            if (session["common_name"], session["connected_since_ts"]) not in current_keys
        ]

        # Find sessions to update (in both current and active)
        update_sessions = [
            conn for conn in current_connections
            if (conn["common_name"], conn["connected_since_ts"]) in active_keys
        ]

        # Insert new sessions
        for session in new_sessions:
            session_id = insert_session(session)
            if session_id:
                logger.info(f"Inserted new session: {session['common_name']} from {session['real_address']}")

        # Update existing sessions
        for session in update_sessions:
            updated = update_session(
                session["common_name"],
                session["connected_since_ts"],
                session["bytes_received"],
                session["bytes_sent"]
            )
            if updated:
                logger.debug(f"Updated session: {session['common_name']}")

        # Mark disconnected sessions
        for session in disconnected_sessions:
            marked = mark_session_disconnected(
                session["common_name"],
                session["connected_since_ts"]
            )
            if marked:
                logger.info(f"Marked session as disconnected: {session['common_name']}")

        logger.info(
            f"Synchronized sessions: {len(new_sessions)} new, "
            f"{len(update_sessions)} updated, {len(disconnected_sessions)} disconnected"
        )

        return True

    except Exception as e:
        logger.error(f"Failed to synchronize sessions: {e}")
        return False


def query_connection_history(
    user: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    ip_address: Optional[str] = None,
    limit: int = 50,
    offset: int = 0
) -> Tuple[List[dict], int]:
    """Query connection history with filters.

    Active connections (disconnected_at IS NULL) are always returned first,
    followed by disconnected connections. This ensures active users are always
    visible regardless of pagination.

    Args:
        user: Filter by common name.
        start_date: Filter by start date (inclusive).
        end_date: Filter by end date (inclusive).
        ip_address: Filter by real IP address.
        limit: Number of records to return.
        offset: Offset for pagination (applies to disconnected connections only).

    Returns:
        Tuple of (list of connection logs, total count).
    """
    try:
        with get_db() as conn:
            cursor = conn.cursor()

            # Build WHERE clause for filters
            where_clause = "WHERE 1=1"
            params = []

            if user:
                where_clause += " AND common_name LIKE ?"
                params.append(f"%{user}%")

            if start_date:
                where_clause += " AND connected_since_ts >= ?"
                params.append(int(start_date.timestamp()))

            if end_date:
                where_clause += " AND connected_since_ts <= ?"
                params.append(int(end_date.timestamp()))

            if ip_address:
                where_clause += " AND real_address LIKE ?"
                params.append(f"%{ip_address}%")

            # Get total count (all records matching filters)
            count_query = f"SELECT COUNT(*) FROM connection_log {where_clause}"
            cursor.execute(count_query, params)
            total = cursor.fetchone()[0]

            # Get all active connections (no limit, just filters)
            # Active connections are always returned first
            active_query = f"SELECT * FROM connection_log {where_clause} AND disconnected_at IS NULL ORDER BY connected_since DESC"
            cursor.execute(active_query, params)
            active_rows = cursor.fetchall()
            active_logs = [dict(row) for row in active_rows]

            # Calculate how many disconnected connections we need
            remaining_slots = limit - len(active_logs)
            disconnected_logs = []

            if remaining_slots > 0:
                # Get disconnected connections with pagination
                disconnected_query = f"SELECT * FROM connection_log {where_clause} AND disconnected_at IS NOT NULL ORDER BY connected_since DESC LIMIT ? OFFSET ?"
                disconnected_params = params.copy()
                disconnected_params.extend([remaining_slots, offset])
                cursor.execute(disconnected_query, disconnected_params)
                disconnected_rows = cursor.fetchall()
                disconnected_logs = [dict(row) for row in disconnected_rows]

            # Merge results: active first, then disconnected
            all_logs = active_logs + disconnected_logs

            return all_logs, total

    except Exception as e:
        logger.error(f"Failed to query connection history: {e}")
        return [], 0


def export_to_csv(
    user: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    ip_address: Optional[str] = None
) -> str:
    """Export connection history to CSV format.

    Args:
        user: Filter by common name.
        start_date: Filter by start date (inclusive).
        end_date: Filter by end date (inclusive).
        ip_address: Filter by real IP address.

    Returns:
        CSV string.
    """
    try:
        with get_db() as conn:
            cursor = conn.cursor()

            # Build query with filters
            query = """
                SELECT id, common_name, real_address, virtual_address,
                       connected_since, disconnected_at,
                       bytes_received, bytes_sent
                FROM connection_log
                WHERE 1=1
            """
            params = []

            if user:
                query += " AND common_name LIKE ?"
                params.append(f"%{user}%")

            if start_date:
                query += " AND connected_since_ts >= ?"
                params.append(int(start_date.timestamp()))

            if end_date:
                query += " AND connected_since_ts <= ?"
                params.append(int(end_date.timestamp()))

            if ip_address:
                query += " AND real_address LIKE ?"
                params.append(f"%{ip_address}%")

            query += " ORDER BY connected_since DESC"

            cursor.execute(query, params)
            rows = cursor.fetchall()

            # Create CSV string
            output = io.StringIO()
            writer = csv.writer(output)

            # Write header
            writer.writerow([
                "id", "common_name", "real_address", "virtual_address",
                "connected_since", "disconnected_at",
                "bytes_received", "bytes_sent"
            ])

            # Write data
            # Text columns are sanitized so a malicious Common Name or address
            # cannot become a formula when the exported CSV is opened in a
            # spreadsheet. Ids and byte counters stay numeric.
            for row in rows:
                writer.writerow([
                    row["id"],
                    _csv_safe(row["common_name"]),
                    _csv_safe(row["real_address"]),
                    _csv_safe(row["virtual_address"]),
                    _csv_safe(row["connected_since"]),
                    _csv_safe(row["disconnected_at"]),
                    row["bytes_received"],
                    row["bytes_sent"],
                ])

            return output.getvalue()

    except Exception as e:
        logger.error(f"Failed to export connection history: {e}")
        return ""


def cleanup_orphaned_sessions() -> int:
    """Cleanup orphaned sessions on backend startup.

    This function marks all active sessions (disconnected_at IS NULL) as
    disconnected using the current timestamp. This handles the case where
    the server or SSH tunnel restarts and we lose track of when sessions
    actually disconnected.

    Returns:
        Number of sessions marked as disconnected.
    """
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE connection_log
                SET disconnected_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                WHERE disconnected_at IS NULL
            """)
            count = cursor.rowcount

            if count > 0:
                logger.warning(f"Marked {count} orphaned sessions as disconnected on startup")

            return count

    except Exception as e:
        logger.error(f"Failed to cleanup orphaned sessions: {e}")
        return 0


def cleanup_old_logs(retention_days: int = 90) -> int:
    """Delete old connection logs based on retention policy.

    Args:
        retention_days: Number of days to retain logs.

    Returns:
        Number of records deleted.
    """
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                DELETE FROM connection_log
                WHERE connected_since < datetime('now', '-' || ? || ' days')
            """, (retention_days,))
            count = cursor.rowcount

            if count > 0:
                logger.info(f"Deleted {count} old connection logs (older than {retention_days} days)")

            return count

    except Exception as e:
        logger.error(f"Failed to cleanup old logs: {e}")
        return 0


def get_user_activity(range_days: int = 30, all_users: Optional[List[str]] = None) -> List[dict]:
    """Get aggregated connection activity stats per user.

    Args:
        range_days: Number of days to look back (default: 30).
        all_users: Optional list of all known CCD users to include users
                   with zero activity (e.g. never connected).

    Returns:
        List of dicts with per-user activity stats.
        Users with connections come first (sorted DESC), then zero-activity users (sorted ASC).
    """
    try:
        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(days=range_days)

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    common_name,
                    COUNT(*) as total_connections,
                    COUNT(CASE WHEN disconnected_at IS NULL THEN 1 END) as active_connections,
                    SUM(bytes_received + bytes_sent) as total_bytes,
                    MAX(connected_since_ts) as last_seen_ts,
                    AVG(CASE WHEN disconnected_at IS NOT NULL
                        THEN (julianday(disconnected_at) - julianday(connected_since_ts, 'unixepoch')) * 86400
                        END) as avg_duration_seconds
                FROM connection_log
                WHERE connected_since_ts >= ?
                GROUP BY common_name
                ORDER BY total_connections DESC
            """, (int(start_time.timestamp()),))

            rows = cursor.fetchall()

        activity_map = {}
        now = datetime.now(timezone.utc)
        for row in rows:
            days_since = None
            last_seen_iso = None
            if row['last_seen_ts'] is not None:
                last_dt = datetime.fromtimestamp(row['last_seen_ts'], tz=timezone.utc)
                days_since = (now - last_dt).days
                last_seen_iso = last_dt.isoformat()

            activity_map[row['common_name']] = {
                'total_connections': row['total_connections'],
                'active_connections': row['active_connections'],
                'total_bytes': row['total_bytes'] or 0,
                'last_seen': last_seen_iso,
                'avg_duration_seconds': row['avg_duration_seconds'],
                'days_since_last_seen': days_since,
            }

        if all_users:
            result = []
            for name in all_users:
                entry = activity_map.get(name, {
                    'total_connections': 0,
                    'active_connections': 0,
                    'total_bytes': 0,
                    'last_seen': None,
                    'avg_duration_seconds': None,
                    'days_since_last_seen': None,
                })
                entry['common_name'] = name
                result.append(entry)

            result.sort(key=lambda u: (-u['total_connections'], u['common_name'].lower()))
        else:
            result = []
            for name, entry in activity_map.items():
                entry['common_name'] = name
                result.append(entry)
            result.sort(key=lambda u: -u['total_connections'])

        return result

    except Exception as e:
        logger.error(f"Failed to get user activity stats: {e}")
        return []


async def cleanup_connection_logs_periodically(interval_hours: int = 24) -> None:
    """Run connection log cleanup task periodically.

    Args:
        interval_hours: Hours between cleanup runs.
    """
    import asyncio

    while True:
        await asyncio.sleep(interval_hours * 3600)
        try:
            cleanup_old_logs(settings.connection_log_retention_days)
        except Exception as e:
            logger.error(f"Connection log cleanup failed: {e}")
