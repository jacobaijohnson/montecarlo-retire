"""Structured logging configuration and request-ID middleware.

Usage
-----
Call ``configure_logging()`` once at application startup (inside the lifespan
handler, before any other module emits a log record).  All modules should then
obtain loggers via::

    import structlog
    logger = structlog.get_logger(__name__)

The middleware automatically binds ``request_id``, ``path``, ``method``, and
``user_id`` (when the JWT is available) to every log record emitted during a
request, and writes a single "request completed" event with ``duration_ms``.
"""

import logging
import time
import uuid
from typing import Optional

import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from retire.config import Environment, settings

# ---------------------------------------------------------------------------
# Structlog configuration
# ---------------------------------------------------------------------------


def configure_logging() -> None:
    """Configure structlog for the application.

    * **Production** — JSON renderer on stdout, compatible with log aggregators
      (Loki, Datadog, CloudWatch, etc.).
    * **Development / Testing** — Coloured ``ConsoleRenderer`` for human
      readability.

    Stdlib ``logging`` is bridged so that third-party libraries (SQLAlchemy,
    uvicorn, httpx, …) funnel through structlog automatically.
    """

    # Processors shared between structlog's own pipeline and the stdlib bridge.
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]

    if settings.env == Environment.PRODUCTION:
        # Production: fully JSON-rendered logs
        renderer: structlog.types.Processor = structlog.processors.JSONRenderer()
    else:
        # Dev / test: pretty coloured output
        renderer = structlog.dev.ConsoleRenderer(colors=True)

    structlog.configure(
        processors=shared_processors
        + [
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.DEBUG if settings.debug else logging.INFO
        ),
        cache_logger_on_first_use=True,
    )

    # Wire stdlib logging through structlog so libraries are captured too.
    formatter = structlog.stdlib.ProcessorFormatter(
        processor=renderer,
        foreign_pre_chain=shared_processors,
    )
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    # Remove any existing handlers to avoid duplicate output.
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.DEBUG if settings.debug else logging.INFO)

    # Suppress noisy libraries while keeping their errors visible.
    logging.getLogger("sqlalchemy.engine").setLevel(
        logging.INFO if settings.debug else logging.WARNING
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


# ---------------------------------------------------------------------------
# Request-ID middleware
# ---------------------------------------------------------------------------

_log = structlog.get_logger(__name__)


class RequestIDMiddleware(BaseHTTPMiddleware):
    """FastAPI middleware that:

    1. Generates a UUID ``request_id`` if the ``X-Request-ID`` header is absent.
    2. Binds ``request_id``, ``path``, ``method``, and ``user_id`` (when the
       JWT claim is available on ``request.state``) to the structlog context for
       the duration of the request.
    3. Logs *request started* and *request completed* events with ``duration_ms``.
    4. Echoes ``X-Request-ID`` back in the response headers (the header is
       already listed in ``expose_headers`` in ``main.py``).
    """

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next):  # type: ignore[override]
        request_id: str = request.headers.get("X-Request-ID") or str(uuid.uuid4())

        # Resolve user_id from request state (set by auth dependencies later).
        # We use a sentinel so we can skip binding when auth hasn't run yet.
        user_id: Optional[str] = getattr(request.state, "user_id", None)

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            path=request.url.path,
            method=request.method,
            **({"user_id": user_id} if user_id is not None else {}),
        )

        _log.info("request started")
        start = time.perf_counter()

        response: Response = await call_next(request)

        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        # Rebind user_id in case auth middleware populated it during the call.
        late_user_id: Optional[str] = getattr(request.state, "user_id", None)
        if late_user_id is not None and late_user_id != user_id:
            structlog.contextvars.bind_contextvars(user_id=late_user_id)

        _log.info(
            "request completed",
            status_code=response.status_code,
            duration_ms=duration_ms,
        )

        response.headers["X-Request-ID"] = request_id
        structlog.contextvars.clear_contextvars()

        return response
