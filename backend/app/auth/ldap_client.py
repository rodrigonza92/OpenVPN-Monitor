"""LDAP authentication client for Active Directory integration."""

import ssl
import logging
from typing import List, Optional, Dict
from urllib.parse import urlparse

from ldap3 import Server, Connection, ALL, SUBTREE, Tls, AUTO_BIND_TLS_BEFORE_BIND
from ldap3.utils.conv import escape_filter_chars

from app.config import settings

logger = logging.getLogger(__name__)

# Distinguishes "no CA configured" from "argument omitted" so a caller can
# override settings with an explicit None.
_UNSET = object()


class LDAPAuthClient:
    """LDAP authentication client for Active Directory."""
    
    def __init__(
        self,
        *,
        tls_ca_cert: Optional[str] = _UNSET,
        allow_insecure_tls: Optional[bool] = _UNSET,
    ):
        """Initialize LDAP client connection.

        The two keyword arguments exist so tests (and future callers) can supply
        the TLS trust decision explicitly instead of mutating global settings.
        """
        self.server = settings.ldap_server
        self.base_dn = settings.ldap_base_dn
        self.domain = settings.ldap_domain
        self.bind_user = settings.ldap_bind_user
        self.bind_password = settings.ldap_bind_password
        self.user_search_base = settings.ldap_user_search_base
        self.group_search_base = settings.ldap_group_search_base
        self.authorized_groups = settings.authorized_groups
        self.start_tls = settings.ldap_start_tls
        self.tls_ca_cert = (
            settings.ldap_tls_ca_cert if tls_ca_cert is _UNSET else tls_ca_cert
        )
        self.allow_insecure_tls = (
            settings.ldap_allow_insecure_tls
            if allow_insecure_tls is _UNSET
            else allow_insecure_tls
        )

        if self._uses_tls() and self.allow_insecure_tls and not self.tls_ca_cert:
            self._warn_insecure_tls(origin="startup")

    def _uses_tls(self) -> bool:
        """Whether an encrypted connection will actually be attempted."""
        server = self.server or ""
        return self.start_tls or server.lower().startswith("ldaps://")

    def _warn_insecure_tls(self, origin: str) -> None:
        """Surface that the directory certificate is not checked."""
        logger.warning(
            "LDAP_ALLOW_INSECURE_TLS is enabled and LDAP_TLS_CA_CERT is not set "
            "(%s): the LDAP server certificate is NOT validated. An attacker on "
            "the network path can impersonate the directory and capture bind and "
            "user credentials. Set LDAP_TLS_CA_CERT or disable "
            "LDAP_ALLOW_INSECURE_TLS.",
            origin,
        )

    def _build_tls(self) -> Optional[Tls]:
        """Build the TLS configuration when LDAP encryption is enabled.

        The certificate is always validated unless LDAP_ALLOW_INSECURE_TLS is
        explicitly enabled: with LDAP_TLS_CA_CERT it is validated against that
        CA, otherwise against the system trust store.

        Returns:
            Tls configuration, or None when the connection is plaintext.
        """
        if self.tls_ca_cert:
            return Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=self.tls_ca_cert)

        if self.allow_insecure_tls:
            self._warn_insecure_tls(origin="tls-connection")
            return Tls(validate=ssl.CERT_NONE)

        return Tls(validate=ssl.CERT_REQUIRED)

    def _connect(self) -> Optional[Connection]:
        """Open a bound service-account connection using the configured TLS mode."""
        raw_url = self.server if "://" in self.server else f"ldap://{self.server}"
        parsed = urlparse(raw_url)
        scheme = parsed.scheme.lower()
        server_host = parsed.hostname
        use_ssl = scheme == "ldaps"
        server_port = parsed.port or (636 if use_ssl else 389)
        tls = self._build_tls() if (use_ssl or self.start_tls) else None
        server = Server(
            server_host, port=server_port, use_ssl=use_ssl, tls=tls, get_info=ALL
        )
        auto_bind = AUTO_BIND_TLS_BEFORE_BIND if self.start_tls else True
        return Connection(
            server, user=self.bind_user, password=self.bind_password, auto_bind=auto_bind
        )

    def get_user_groups(self, username: str) -> Optional[List[str]]:
        """Re-fetch a user's AD groups using the service account.

        Returns:
            The group list, or None when the directory could not be reached,
            so callers can tell 'unknown' apart from 'no groups'.
        """
        conn = None
        try:
            conn = self._connect()
            if not conn or not conn.bind():
                return None
            user_dn = self._get_user_dn(conn, username)
            if not user_dn:
                return []
            return self._get_user_groups(conn, user_dn)
        except Exception as e:
            logger.warning("Group revalidation failed for %s: %s", username, e)
            return None
        finally:
            if conn is not None:
                try:
                    conn.unbind()
                except Exception:
                    pass

    def authenticate(self, username: str, password: str) -> Optional[Dict]:
        """
        Authenticate user against Active Directory and retrieve group memberships.
        
        Args:
            username: User's login name (sAMAccountName)
            password: User's password
            
        Returns:
            Dictionary with user info if authenticated and authorized, None otherwise
        """
        try:
            # Parse LDAP server URL to extract scheme, host and port
            raw_url = self.server if "://" in self.server else f"ldap://{self.server}"
            parsed = urlparse(raw_url)
            scheme = parsed.scheme.lower()
            server_host = parsed.hostname
            use_ssl = scheme == "ldaps"
            server_port = parsed.port or (636 if use_ssl else 389)

            logger.debug(
                "Attempting to connect to LDAP server: %s:%s (ssl=%s, start_tls=%s)",
                server_host, server_port, use_ssl, self.start_tls,
            )
            logger.debug("Binding with service account")
            logger.debug(f"Authenticating user: {username[:3]}***")

            # Build TLS configuration when encryption is enabled
            tls = self._build_tls() if (use_ssl or self.start_tls) else None

            # Connect to LDAP server
            server = Server(
                server_host,
                port=server_port,
                use_ssl=use_ssl,
                tls=tls,
                get_info=ALL
            )

            # When StartTLS is enabled, negotiate TLS before binding
            auto_bind = AUTO_BIND_TLS_BEFORE_BIND if self.start_tls else True

            logger.debug("Server object created, attempting bind with service account...")
            
            # Bind with service account
            conn = Connection(
                server,
                user=self.bind_user,
                password=self.bind_password,
                auto_bind=auto_bind
            )
            
            if not conn.bind():
                logger.error("Failed to bind with service account")
                return None
            
            logger.debug(f"Service account bind successful. LDAP connection established to {server_host}:{server_port}")
            
            # Search for user
            logger.debug(f"Searching for user '{username}' in search base: {self.user_search_base}")
            user_dn = self._get_user_dn(conn, username)
            if not user_dn:
                logger.warning(f"User not found in AD: {username}")
                return None
            
            logger.debug("User found in directory")
            
            # Authenticate user by binding with their credentials
            try:
                logger.debug("Attempting to authenticate user with their credentials...")
                user_conn = Connection(
                    server,
                    user=user_dn,
                    password=password,
                    auto_bind=auto_bind
                )
                
                if not user_conn.bind():
                    logger.warning(f"User bind failed - invalid credentials for user: {username}")
                    return None
                
                logger.debug(f"User authenticated successfully: {username}")
                user_conn.unbind()
                
            except Exception as e:
                logger.warning(f"Authentication exception for user {username}: {e}")
                return None
            
            # Get user's group memberships
            logger.debug("Retrieving group memberships for user...")
            groups = self._get_user_groups(conn, user_dn)
            logger.debug(f"User groups: {groups}")
            
            # Check authorization
            logger.debug(f"Checking authorization against required groups: {self.authorized_groups}")
            is_authorized = any(group in self.authorized_groups for group in groups)
            
            if not is_authorized:
                logger.warning(
                    f"User {username} not authorized. Groups: {groups}, "
                    f"Required: {self.authorized_groups}"
                )
                return None
            
            logger.debug("User is authorized. Found matching group(s).")
            
            # Get user attributes
            user_info = self._get_user_attributes(conn, user_dn)
            
            conn.unbind()
            
            logger.debug(f"Authentication successful for user {username}. Returning user info.")
            return {
                "username": username,
                "dn": user_dn,
                "groups": groups,
                "is_authorized": is_authorized,
                "display_name": user_info.get("displayName", [username])[0],
                "email": user_info.get("mail", [""])[0],
            }
            
        except Exception as e:
            logger.error(f"LDAP authentication error: {e}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            return None
    
    def _get_user_dn(self, conn: Connection, username: str) -> Optional[str]:
        """Get user's distinguished name."""
        try:
            logger.debug(f"Searching for user in {self.user_search_base}")
            conn.search(
                search_base=self.user_search_base,
                search_filter=f'(sAMAccountName={escape_filter_chars(username)})',
                search_scope=SUBTREE,
                attributes=['distinguishedName']
            )
            
            logger.debug(f"Search returned {len(conn.entries)} entries")
            if conn.entries:
                user_dn = conn.entries[0].distinguishedName.value
                return user_dn
            logger.warning(f"No entries found for user {username}")
            return None
        except Exception as e:
            logger.error(f"Error searching for user DN: {e}")
            return None
    
    def _get_user_groups(self, conn: Connection, user_dn: str) -> List[str]:
        """Get user's group memberships."""
        try:
            logger.debug(f"Searching for groups in {self.group_search_base}")
            conn.search(
                search_base=self.group_search_base,
                search_filter=f'(member={escape_filter_chars(user_dn)})',
                search_scope=SUBTREE,
                attributes=['cn']
            )
            
            logger.debug(f"Group search returned {len(conn.entries)} entries")
            groups = []
            for entry in conn.entries:
                if hasattr(entry, 'cn'):
                    groups.append(entry.cn.value)
            
            logger.debug(f"User is member of {len(groups)} groups: {groups}")
            return groups
        except Exception as e:
            logger.error(f"Error getting user groups: {e}")
            return []
    
    def _get_user_attributes(self, conn: Connection, user_dn: str) -> Dict:
        """Get user attributes."""
        try:
            conn.search(
                search_base=user_dn,
                search_filter='(objectClass=*)',
                search_scope=SUBTREE,
                attributes=['displayName', 'mail', 'givenName', 'sn']
            )
            
            if conn.entries:
                entry = conn.entries[0]
                attrs = {}
                
                if hasattr(entry, 'displayName'):
                    attrs['displayName'] = entry.displayName.values
                if hasattr(entry, 'mail'):
                    attrs['mail'] = entry.mail.values
                if hasattr(entry, 'givenName'):
                    attrs['givenName'] = entry.givenName.values
                if hasattr(entry, 'sn'):
                    attrs['sn'] = entry.sn.values
                
                return attrs
            
            return {}
        except Exception as e:
            logger.error(f"Error getting user attributes: {e}")
            return {}
