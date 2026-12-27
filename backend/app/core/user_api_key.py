"""Per-request Gemini API key context. Keys are never persisted by the backend."""
from contextvars import ContextVar
from typing import Generator, Optional

from fastapi import Header, HTTPException

_request_gemini_api_key: ContextVar[Optional[str]] = ContextVar(
    "request_gemini_api_key", default=None
)


def get_user_gemini_api_key() -> Optional[str]:
    return _request_gemini_api_key.get()


async def get_request_gemini_api_key(
    x_gemini_api_key: Optional[str] = Header(default=None),
) -> Generator[None, None, None]:
    key = (x_gemini_api_key or "").strip()
    if key and (len(key) < 20 or len(key) > 256):
        raise HTTPException(status_code=400, detail="Gemini API key format is invalid.")
    token = _request_gemini_api_key.set(key or None)
    try:
        yield
    finally:
        _request_gemini_api_key.reset(token)
