"""JWT token handling for authentication."""

from datetime import datetime, timedelta
from typing import Dict, Optional
from jose import JWTError, jwt
from app.config import settings
import logging

logger = logging.getLogger(__name__)


class JWTHandler:
    """JWT token handler for authentication."""
    
    def __init__(self):
        """Initialize JWT handler."""
        self.secret_key = settings.jwt_secret_key
        self.algorithm = settings.jwt_algorithm
        self.expiration_minutes = settings.jwt_expiration_minutes
    
    def create_token(self, user_data: Dict) -> str:
        """
        Create JWT token for authenticated user.
        
        Args:
            user_data: Dictionary containing user information
            
        Returns:
            JWT token string
        """
        try:
            payload = {
                "sub": user_data["username"],
                "display_name": user_data["display_name"],
                "email": user_data["email"],
                "groups": user_data["groups"],
                "exp": datetime.utcnow() + timedelta(minutes=self.expiration_minutes),
                "iat": datetime.utcnow(),
            }
            token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
            logger.info(f"Token created for user: {user_data['username']}")
            return token
        except Exception as e:
            logger.error(f"Error creating token: {e}")
            raise
    
    def decode_token(self, token: str) -> Optional[Dict]:
        """
        Decode and validate JWT token.
        
        Args:
            token: JWT token string
            
        Returns:
            Decoded token payload if valid, None otherwise
        """
        try:
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.algorithm]
            )
            return payload
        except JWTError as e:
            logger.warning(f"Invalid token: {e}")
            return None
        except Exception as e:
            logger.error(f"Error decoding token: {e}")
            return None
    
    def verify_token(self, token: str) -> Optional[Dict]:
        """
        Verify JWT token and return user information.
        
        Args:
            token: JWT token string
            
        Returns:
            User information if token is valid, None otherwise
        """
        payload = self.decode_token(token)
        if not payload:
            return None
        
        # Check if user is still authorized (optional: re-check groups)
        user_groups = payload.get("groups", [])
        is_authorized = any(
            group in settings.authorized_groups 
            for group in user_groups
        )
        
        if not is_authorized:
            logger.warning(f"Token user no longer authorized: {payload.get('sub')}")
            return None
        
        return {
            "username": payload["sub"],
            "display_name": payload["display_name"],
            "email": payload["email"],
            "groups": user_groups,
        }
