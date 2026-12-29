"""Vendored cloud-only client for the OpenMotics cloud API."""

from .client import (
    AuthenticationError,
    OpenMoticsCloud,
    OpenMoticsConnectionError,
    OpenMoticsConnectionSslError,
    OpenMoticsConnectionTimeoutError,
    OpenMoticsError,
)
from .models import Installation

__all__ = [
    "AuthenticationError",
    "Installation",
    "OpenMoticsCloud",
    "OpenMoticsConnectionError",
    "OpenMoticsConnectionSslError",
    "OpenMoticsConnectionTimeoutError",
    "OpenMoticsError",
]
