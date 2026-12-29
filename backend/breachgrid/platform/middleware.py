"""The outer layer of every request: ID, size limit, cross-site check, security headers, access log."""

import logging
import time
from uuid import uuid4

from fastapi import HTTPException
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from breachgrid.platform.logs import request_id
from breachgrid.platform.problems import problem_response

log = logging.getLogger("breachgrid.access")

MAX_BODY = 64 * 1024
LARGER_BODIES = {"/api/v1/assets/import": 1024 * 1024}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=()",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}


class RequestGuard:
    def __init__(self, app: ASGIApp, https_only: bool = False) -> None:
        self.app = app
        self.headers = dict(SECURITY_HEADERS)
        if https_only:
            self.headers["Strict-Transport-Security"] = "max-age=31536000"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        identifier = uuid4().hex
        token = request_id.set(identifier)
        started = time.perf_counter()
        status = 0

        async def guarded_send(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = identifier
                for name, value in self.headers.items():
                    headers[name] = value
                if scope["path"].startswith("/api/"):
                    headers["Cache-Control"] = "no-store"
            await send(message)

        received = 0
        limit = LARGER_BODIES.get(scope["path"], MAX_BODY)

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise HTTPException(413)
            return message

        try:
            headers = Headers(scope=scope)
            length = headers.get("content-length", "0")
            if scope["method"] not in SAFE_METHODS and headers.get("sec-fetch-site") in {
                "cross-site",
                "same-site",
            }:
                await problem_response(403, "Requests from other sites are not accepted.")(
                    scope, receive, guarded_send
                )
            elif length.isdecimal() and int(length) > limit:
                await problem_response(413)(scope, receive, guarded_send)
            else:
                await self.app(scope, limited_receive, guarded_send)
        except Exception:
            log.exception("unhandled error")
            if status:
                raise
            await problem_response(500)(scope, receive, guarded_send)
        finally:
            log.info(
                "request",
                extra={
                    "fields": {
                        "method": scope["method"],
                        "path": scope["path"],
                        "status": status,
                        "ms": round((time.perf_counter() - started) * 1000, 1),
                    }
                },
            )
            request_id.reset(token)
