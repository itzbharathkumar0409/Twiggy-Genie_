"""Twiggy Genie FastAPI application entrypoint."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import db as db_mod
from app.api import auth, cart, catalog, chat, eval_token, orders
from app.config import get_settings
from app.errors import AppError
from app.services.order_simulator import run_order_simulator
from mcp_server.server import BearerAuthASGIMiddleware, create_mcp_server


def create_app() -> FastAPI:
    settings = get_settings()
    local_mcp_server = create_mcp_server()
    local_mcp_app = BearerAuthASGIMiddleware(local_mcp_server.streamable_http_app())

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        stop_event = asyncio.Event()
        sim_task: asyncio.Task | None = None

        if settings.enable_order_simulator:
            sim_task = asyncio.create_task(run_order_simulator(stop_event))

        async with local_mcp_server.session_manager.run():
            try:
                yield
            finally:
                stop_event.set()
                if sim_task is not None:
                    sim_task.cancel()
                    try:
                        await sim_task
                    except (asyncio.CancelledError, Exception):
                        pass

    app = FastAPI(
        title="Twiggy Genie API",
        version="1.0.0",
        description="AI Food Ordering Platform — Commerce API, Safety Layer, Remote MCP Server & Genie Agent",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.get_cors_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code, content=exc.to_dict())

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "code": "VALIDATION_ERROR",
                "message": "Invalid request payload.",
                "hint": "Check field types and required parameters.",
                "details": {"errors": exc.errors()},
            },
        )

    @app.get("/health", tags=["system"])
    def health():
        with db_mod.SessionLocal() as session:
            session.execute(text("SELECT 1"))
        return {"status": "ok", "service": "twiggy-genie"}

    app.include_router(auth.router)
    app.include_router(eval_token.router)
    app.include_router(catalog.router)
    app.include_router(cart.router)
    app.include_router(orders.router)
    app.include_router(chat.router)

    # Mount remote MCP server (Streamable HTTP) at /mcp
    app.mount("/mcp", local_mcp_app)

    return app


app = create_app()
