"""Database module for stats persistence."""

import sqlite3
from pathlib import Path
from contextlib import contextmanager
import logging

logger = logging.getLogger(__name__)

# Database file path - try Docker path first, fallback to local development path
DB_PATH = Path("/app/data/stats.db")

# Fallback path for local development (when /app is not writable)
LOCAL_DB_PATH = Path("./data/stats.db")


def init_database() -> None:
    """Initialize the SQLite database with required tables."""
    global DB_PATH

    # Try to create the database directory at the configured path
    try:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        logger.info(f"Using database path: {DB_PATH}")
    except (PermissionError, OSError) as e:
        # Fallback to local development path if Docker path is not writable
        logger.warning(f"Cannot use Docker path {DB_PATH}: {e}")
        logger.info("Falling back to local development path")
        DB_PATH = LOCAL_DB_PATH
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        logger.info(f"Using database path: {DB_PATH}")
    
    with get_db() as conn:
        cursor = conn.cursor()

        # Create global_stats table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS global_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME NOT NULL,
                bytes_in BIGINT NOT NULL,
                bytes_out BIGINT NOT NULL,
                client_count INTEGER NOT NULL
            )
        """)

        # Create indexes for global_stats
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_global_stats_timestamp
            ON global_stats(timestamp)
        """)

        # Create client_stats table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS client_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                common_name TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                bytes_received BIGINT NOT NULL,
                bytes_sent BIGINT NOT NULL
            )
        """)

        # Create indexes for client_stats
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_client_stats_common_name
            ON client_stats(common_name)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_client_stats_timestamp
            ON client_stats(timestamp)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_client_stats_cn_timestamp
            ON client_stats(common_name, timestamp)
        """)

        # Create connection_log table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS connection_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                common_name TEXT NOT NULL,
                real_address TEXT NOT NULL,
                virtual_address TEXT NOT NULL,
                connected_since DATETIME NOT NULL,
                connected_since_ts INTEGER NOT NULL,
                disconnected_at DATETIME,
                bytes_received BIGINT NOT NULL DEFAULT 0,
                bytes_sent BIGINT NOT NULL DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(common_name, connected_since_ts)
            )
        """)

        # Create indexes for connection_log
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_connection_log_common_name
            ON connection_log(common_name)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_connection_log_connected_since
            ON connection_log(connected_since)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_connection_log_disconnected_at
            ON connection_log(disconnected_at)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_connection_log_real_address
            ON connection_log(real_address)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_connection_log_cn_ts
            ON connection_log(common_name, connected_since_ts)
        """)

        conn.commit()


@contextmanager
def get_db():
    """Context manager for database connections.

    Yields:
        sqlite3.Connection: Database connection
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
