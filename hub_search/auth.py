"""Token management for Red Hat SSO."""

import time
from dataclasses import dataclass
from typing import Optional

import requests

DEFAULT_AUTH_URL = (
    "https://sso.redhat.com/auth/realms/redhat-external/protocol/openid-connect/token"
)
CLIENT_ID = "cloud-services"


@dataclass
class TokenCache:
    access_token: str
    expires_at: float


_cache: dict[str, TokenCache] = {}


def get_access_token(refresh_token: str, auth_url: Optional[str] = None) -> str:
    """Exchange an offline/refresh token for a short-lived access token.

    Caches results and refreshes 60s before expiry.
    """
    url = auth_url or DEFAULT_AUTH_URL
    cache_key = refresh_token[:32]

    cached = _cache.get(cache_key)
    if cached and cached.expires_at > time.time() + 60:
        return cached.access_token

    resp = requests.post(
        url,
        data={
            "grant_type": "refresh_token",
            "client_id": CLIENT_ID,
            "refresh_token": refresh_token,
        },
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()

    token = data["access_token"]
    expires_in = data.get("expires_in", 900)
    _cache[cache_key] = TokenCache(
        access_token=token,
        expires_at=time.time() + expires_in,
    )
    return token
