"""Security and input-validation helpers shared by HTTP routes."""

import hashlib
import hmac
import ipaddress
import os
import re
import socket
from typing import Optional
from urllib.parse import urlparse


def hash_password(password: str) -> str:
    """Return the salted SHA-256 hex digest used for admin/plaza passwords."""
    return hashlib.sha256(('haigui_salt_' + password).encode('utf-8')).hexdigest()


def verify_password(password: str, password_hash: str) -> bool:
    """Constant-time comparison of a plaintext password against a stored hash."""
    if not password_hash:
        return False
    return hmac.compare_digest(hash_password(password), password_hash)


def safe_story_path(directory: str, filename: Optional[str]) -> Optional[str]:
    """Resolve a story filename inside directory, or None for unsafe names."""
    filename = filename or ''
    if os.path.basename(filename) != filename or not re.fullmatch(r'[0-9a-f-]{36}\.json', filename):
        return None
    root = os.path.abspath(directory)
    path = os.path.abspath(os.path.join(root, filename))
    return path if os.path.commonpath([root, path]) == root else None


def valid_custom_api_url(value: str) -> bool:
    """Only permit public HTTPS OpenAI-compatible endpoints."""
    try:
        parsed = urlparse(value)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
            return False
        for info in socket.getaddrinfo(parsed.hostname, None):
            address = ipaddress.ip_address(info[4][0])
            if (address.is_private or address.is_loopback or address.is_link_local
                    or address.is_multicast or address.is_reserved or address.is_unspecified):
                return False
        return True
    except (ValueError, socket.gaierror):
        return False
