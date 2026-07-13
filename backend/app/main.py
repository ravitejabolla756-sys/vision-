from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import ApiError, api_error_handler, validation_error_handler
from app.api.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.middleware import RequestIDMiddleware
from app.main_state import set_realtime_components
from app.services.realtime import RealtimeConnectionManager, RedisRealtimeBroker

configure_logging(get_settings().log_level)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    current_settings = get_settings()
    manager = RealtimeConnectionManager(
        max_connections_per_user=current_settings.realtime_max_connections_per_user,
        queue_size=current_settings.realtime_connection_queue_size,
    )
    broker = RedisRealtimeBroker(settings=current_settings, manager=manager)
    set_realtime_components(broker=broker, manager=manager)
    await broker.start()
    try:
        yield
    finally:
        await broker.stop()
        set_realtime_components(broker=None, manager=None)


app = FastAPI(
    title="VisionGuard AI Backend",
    version="0.1.0",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(RequestIDMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_exception_handler(ApiError, api_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.include_router(api_router)
