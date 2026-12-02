"""Authentication for private service calls; never used as browser authentication."""

from __future__ import annotations

import secrets

from starlette.responses import JSONResponse

from riskdesk.config import settings


class InternalTokenMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") == "/healthz":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        supplied = headers.get(b"authorization", b"").decode()
        expected = f"Bearer {settings.internal_token}"
        if not settings.internal_token or not secrets.compare_digest(supplied, expected):
            await JSONResponse({"detail": "Internal service authentication required."}, status_code=401)(
                scope, receive, send
            )
            return
        if not headers.get(b"x-user-id"):
            await JSONResponse({"detail": "An authenticated task owner is required."}, status_code=403)(
                scope, receive, send
            )
            return
        await self.app(scope, receive, send)


def internal_headers(user_id: str) -> dict[str, str]:
    if not settings.internal_token:
        raise ValueError("Internal service authentication is not configured.")
    return {"Authorization": f"Bearer {settings.internal_token}", "X-User-ID": user_id}
