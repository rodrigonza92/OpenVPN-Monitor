"""Service for communicating with OpenVPN management interface."""

import socket
import time
import logging
import threading
from dataclasses import dataclass
from typing import List
from contextlib import contextmanager

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class ConnectionItem:
    """Represents a managed socket connection and its last usage timestamp."""

    sock: socket.socket
    last_used: float


class ConnectionPool:
    """Simple connection pool for OpenVPN management interface."""

    def __init__(self, max_connections: int = None, max_idle_time: int = None):
        self.max_connections = max_connections or settings.openvpn_connection_pool_size
        self.max_idle_time = max_idle_time or settings.openvpn_connection_pool_idle_seconds
        self._pool: List[ConnectionItem] = []
        self._lock = threading.Lock()
        self._created_count = 0

    def _create_connection(self) -> socket.socket:
        sock = socket.create_connection(
            (settings.openvpn_host, settings.openvpn_port),
            timeout=settings.openvpn_timeout,
        )
        self._created_count += 1
        logger.debug(f"Created new OpenVPN connection #{self._created_count}")
        return sock

    def _is_alive(self, sock: socket.socket) -> bool:
        try:
            sock.settimeout(0.1)
            data = sock.recv(1, socket.MSG_PEEK)
            if data == b"":
                return False
            return True
        except socket.timeout:
            return True
        except (socket.error, OSError):
            return False
        finally:
            try:
                sock.settimeout(settings.openvpn_timeout)
            except Exception:
                pass

    def get_connection(self) -> socket.socket:
        with self._lock:
            while self._pool:
                item = self._pool.pop()
                if time.time() - item.last_used > self.max_idle_time:
                    try:
                        item.sock.close()
                    except Exception:
                        pass
                    continue
                if not self._is_alive(item.sock):
                    try:
                        item.sock.close()
                    except Exception:
                        pass
                    continue
                logger.debug("Reusing existing OpenVPN connection from pool")
                return item.sock

        return self._create_connection()

    def return_connection(self, sock: socket.socket) -> None:
        if not sock:
            return

        with self._lock:
            if len(self._pool) < self.max_connections and self._is_alive(sock):
                try:
                    sock.settimeout(settings.openvpn_timeout)
                except Exception:
                    pass
                self._pool.append(ConnectionItem(sock=sock, last_used=time.time()))
                logger.debug(f"Returned connection to pool. Pool size: {len(self._pool)}")
                return

        try:
            sock.close()
        except Exception:
            pass

    def close_all(self) -> None:
        with self._lock:
            for item in self._pool:
                try:
                    item.sock.close()
                except Exception:
                    pass
            self._pool.clear()
            logger.debug("Closed all connections in pool")


class OpenVPNService:
    """Service for interacting with OpenVPN management interface."""

    def __init__(self):
        self.host = settings.openvpn_host
        self.port = settings.openvpn_port
        self.timeout = settings.openvpn_timeout
        self._pool = ConnectionPool()

    @contextmanager
    def _get_connection(self):
        sock = None
        try:
            sock = self._pool.get_connection()
            yield sock
        finally:
            if sock:
                self._pool.return_connection(sock)

    def send_command(self, command: str) -> str:
        logger.debug(
            f"Attempting to connect to OpenVPN management interface. "
            f"Host: {self.host}, Port: {self.port}, Timeout: {self.timeout}s, Command: {command}"
        )

        try:
            with self._get_connection() as sock:
                logger.debug(
                    f"Successfully connected to OpenVPN management interface at {self.host}:{self.port}"
                )

                sock.recv(1024)
                sock.sendall(f"{command}\n".encode("utf-8"))
                time.sleep(settings.openvpn_command_delay)
                sock.sendall(b"quit\n")

                response = b""
                while True:
                    try:
                        data = sock.recv(4096)
                        if not data:
                            break
                        response += data
                    except socket.timeout:
                        break

                result = response.decode("utf-8", errors="ignore")
                logger.debug(
                    f"Successfully received response from OpenVPN. Response length: {len(result)} bytes"
                )
                return result

        except (socket.error, socket.timeout) as e:
            logger.error(
                f"Failed to connect to OpenVPN management interface. "
                f"Host: {self.host}, Port: {self.port}, Timeout: {self.timeout}s. "
                f"Error type: {type(e).__name__}, Error message: {e}"
            )
            raise ConnectionError(f"Could not connect to {self.host}:{self.port} - {e}")

    def get_status(self) -> str:
        return self.send_command("status 2")

    def kill_client(self, common_name: str) -> str:
        return self.send_command(f"kill {common_name}")

    def close_pool(self) -> None:
        self._pool.close_all()

    def get_routing_table(self) -> str:
        return self.send_command("status 2")


openvpn_service = OpenVPNService()
