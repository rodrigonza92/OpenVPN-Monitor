"""Service for collecting and storing OpenVPN stats."""

import re
import logging
from datetime import datetime, timezone
from typing import List

from app.services import openvpn_service
from app.database import get_db
from app.config import settings

logger = logging.getLogger(__name__)


def parse_load_stats(response: str) -> dict:
    """Parse the response from 'load-stats' command.

    Args:
        response: Raw response from OpenVPN management interface.

    Returns:
        Dictionary with parsed stats.

    Raises:
        ValueError: If response format is invalid.
    """
    # Expected format: SUCCESS: nclients=3,bytesin=150234,bytesout=450923
    pattern = r'SUCCESS:\s*nclients=(\d+),bytesin=(\d+),bytesout=(\d+)'
    match = re.search(pattern, response)

    if not match:
        raise ValueError(f"Invalid load-stats response: {response}")

    return {
        "client_count": int(match.group(1)),
        "bytes_in": int(match.group(2)),
        "bytes_out": int(match.group(3))
    }


def parse_client_stats(response: str) -> List[dict]:
    """Parse client stats from 'status 2' command.

    Args:
        response: Raw response from OpenVPN management interface.

    Returns:
        List of dictionaries with client stats.
    """
    clients = []

    for line in response.splitlines():
        if line.startswith("CLIENT_LIST"):
            parts = line.split(",")
            try:
                # CLIENT_LIST,Common Name,Real Address,Virtual Address,Bytes Received,Bytes Sent,...
                common_name = parts[1]
                bytes_received = int(parts[5])
                bytes_sent = int(parts[6])

                clients.append({
                    "common_name": common_name,
                    "bytes_received": bytes_received,
                    "bytes_sent": bytes_sent
                })
            except (IndexError, ValueError) as e:
                logger.warning(f"Failed to parse client line: {line}, error: {e}")
                continue

    return clients


def collect_and_store_stats() -> bool:
    """Collect stats from OpenVPN and store in database.

    Returns:
        True if collection was successful, False otherwise.
    """
    timestamp = datetime.now(timezone.utc)

    try:
        # Get global stats
        global_response = openvpn_service.send_command("load-stats")
        global_stats = parse_load_stats(global_response)

        # Get client stats
        client_response = openvpn_service.send_command("status 2")
        client_stats = parse_client_stats(client_response)

        # Store in database
        with get_db() as conn:
            cursor = conn.cursor()

            # Insert global stats
            cursor.execute("""
                INSERT INTO global_stats (timestamp, bytes_in, bytes_out, client_count)
                VALUES (?, ?, ?, ?)
            """, (
                timestamp,
                global_stats["bytes_in"],
                global_stats["bytes_out"],
                global_stats["client_count"]
            ))

            # Insert client stats
            for client in client_stats:
                cursor.execute("""
                    INSERT INTO client_stats (common_name, timestamp, bytes_received, bytes_sent)
                    VALUES (?, ?, ?, ?)
                """, (
                    client["common_name"],
                    timestamp,
                    client["bytes_received"],
                    client["bytes_sent"]
                ))

            logger.info(
                f"Collected stats: {global_stats['client_count']} clients, "
                f"{len(client_stats)} client records"
            )

        return True

    except Exception as e:
        logger.error(f"Failed to collect stats: {e}")
        return False


async def collect_stats_with_retry(max_retries: int = 3) -> bool:
    """Collect stats with retry logic for SSH tunnel resilience.

    Args:
        max_retries: Maximum number of retry attempts.

    Returns:
        True if collection was successful, False otherwise.
    """
    import asyncio

    for attempt in range(max_retries):
        success = collect_and_store_stats()

        if success:
            return True

        if attempt < max_retries - 1:
            wait_time = 10 * (2 ** attempt)  # 10s, 20s, 40s
            logger.warning(
                f"Collection attempt {attempt + 1} failed, "
                f"retrying in {wait_time} seconds..."
            )
            await asyncio.sleep(wait_time)

    logger.error(f"Failed to collect stats after {max_retries} attempts")
    return False


def cleanup_old_stats(retention_days: int = 30) -> int:
    """Delete stats records older than retention period.

    Args:
        retention_days: Number of days to retain data.

    Returns:
        Number of records deleted.
    """
    with get_db() as conn:
        cursor = conn.cursor()

        # Delete old global stats
        cursor.execute("""
            DELETE FROM global_stats
            WHERE timestamp < datetime('now', '-' || ? || ' days')
        """, (retention_days,))
        global_deleted = cursor.rowcount

        # Delete old client stats
        cursor.execute("""
            DELETE FROM client_stats
            WHERE timestamp < datetime('now', '-' || ? || ' days')
        """, (retention_days,))
        client_deleted = cursor.rowcount

        total_deleted = global_deleted + client_deleted

        if total_deleted > 0:
            logger.info(
                f"Cleanup: Deleted {global_deleted} global records "
                f"and {client_deleted} client records"
            )

        return total_deleted


async def cleanup_stats_periodically(interval_hours: int = 24) -> None:
    """Run cleanup task periodically.

    Args:
        interval_hours: Hours between cleanup runs.
    """
    import asyncio

    while True:
        await asyncio.sleep(interval_hours * 3600)
        try:
            cleanup_old_stats(settings.stats_retention_days)
        except Exception as e:
            logger.error(f"Cleanup failed: {e}")
