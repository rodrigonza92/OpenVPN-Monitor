"""Rate limiter configuration for API endpoints.

This module is separated from main.py to avoid circular import issues
with route modules that need to import the limiter.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address

# Initialize rate limiter
# This can be imported by route modules without causing circular dependencies
limiter = Limiter(key_func=get_remote_address)
