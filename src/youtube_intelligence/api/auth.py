"""
API Key Authentication for YouTube Intelligence API.

Uses X-API-Key header for simple authentication.
Valid API keys are stored in YOUTUBE_API_KEYS environment variable (comma-separated).
"""

import os
from typing import Optional
from fastapi import Header, HTTPException, status


def get_valid_api_keys() -> set[str]:
    """
    Get valid API keys from environment.

    Returns:
        Set of valid API key strings
    """
    keys_env = os.environ.get("YOUTUBE_API_KEYS")
    if keys_env:
        return {key.strip() for key in keys_env.split(",") if key.strip()}

    api_key = os.environ.get("API_KEY")
    if api_key:
        return {api_key.strip()}

    return set()


async def verify_api_key(x_api_key: Optional[str] = Header(None)) -> str:
    """
    Verify API key from X-API-Key header.

    Args:
        x_api_key: API key from request header

    Returns:
        The validated API key

    Raises:
        HTTPException: If API key is missing or invalid
    """
    if not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    valid_keys = get_valid_api_keys()
    if not valid_keys:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="API keys not configured. Set YOUTUBE_API_KEYS or API_KEY.",
        )
    if x_api_key not in valid_keys:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    return x_api_key
