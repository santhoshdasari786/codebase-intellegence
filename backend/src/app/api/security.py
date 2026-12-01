"""Local-only protection: host and origin checks and browser security headers.

No cross-origin headers are ever sent, so other websites cannot read responses.
"""

from urllib.parse import urlsplit

from fastapi import FastAPI
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import AppError, ErrorCode, ensure_trace_id, error_response
from app.core.logging import get_logger
from app.core.settings import Settings

CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "img-src 'self' data:",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _host_name(host: str) -> str:
    try:
        return urlsplit(f"//{host}").hostname or ""
    except ValueError:
        return ""


class SecurityMiddleware:
    def __init__(self, app: ASGIApp, allowed_hosts: list[str]) -> None:
        self.app = app
        self.allowed_hosts = frozenset(host.lower() for host in allowed_hosts)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers[name] = value
            await send(message)

        refusal = self._refusal(scope)
        if refusal is None:
            await self.app(scope, receive, send_with_headers)
            return
        error, reason = refusal
        trace_id = ensure_trace_id(scope)
        get_logger(__name__).warning(
            "request.refused", reason=reason, path=scope["path"], trace_id=trace_id
        )
        await error_response(error, trace_id)(scope, receive, send_with_headers)

    def _refusal(self, scope: Scope) -> tuple[AppError, str] | None:
        headers = Headers(scope=scope)
        host = headers.get("host", "")
        if _host_name(host) not in self.allowed_hosts:
            return AppError(ErrorCode.FORBIDDEN_REQUEST, status=400), "host"
        origin = headers.get("origin")
        if scope["method"] in _SAFE_METHODS or origin is None:
            return None
        if origin.lower() != f"{scope['scheme']}://{host}".lower():
            return AppError(ErrorCode.FORBIDDEN_REQUEST), "origin"
        return None


def install_security(app: FastAPI, settings: Settings) -> None:
    app.add_middleware(SecurityMiddleware, allowed_hosts=settings.allowed_hosts)
