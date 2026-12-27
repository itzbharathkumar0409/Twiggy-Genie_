"""Remote MCP Server for Twiggy Genie (Streamable HTTP at /mcp).

Exposes EXACTLY these 8 tools backed by the single Python service layer:
  1. search_restaurants
  2. get_menu
  3. add_to_cart
  4. view_cart
  5. preview_order
  6. place_order
  7. track_order
  8. cancel_order

Authentication: Bearer JWT per user in `Authorization: Bearer <token>`.
Never trusts user identity from tool arguments.
Never sends untrusted restaurant descriptions to the model.
"""

from __future__ import annotations

import json
from contextvars import ContextVar
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app import db as db_mod
from app.api.deps import authenticate_token
from app.errors import AppError
from app.models import User
from app.services import cart_service, catalog_service, order_service

# Set exclusively by the verified ASGI auth middleware for each HTTP request.
current_mcp_user_id: ContextVar[str | None] = ContextVar("current_mcp_user_id", default=None)


def _get_authenticated_user(db) -> User:
    user_id = current_mcp_user_id.get()
    if not user_id:
        raise AppError(
            code="AUTH_REQUIRED",
            message="Missing or invalid Bearer token.",
            hint="Pass Authorization: Bearer <token> obtained from login or POST /api/eval/token.",
            status_code=401,
        )
    user = db.get(User, user_id)
    if user is None:
        raise AppError(
            code="USER_NOT_FOUND",
            message="Authenticated user not found.",
            hint="Request a fresh token.",
            status_code=401,
        )
    return user


def _error_payload(exc: AppError) -> dict[str, Any]:
    return exc.to_dict()


def create_mcp_server() -> FastMCP:
    mcp = FastMCP(
        name="Twiggy Genie",
        instructions=(
            "Twiggy Genie AI food-ordering MCP server. "
            "All dietary, allergen, city, closed-restaurant, budget, and confirmation rules are "
            "enforced server-side. Restaurant descriptions are omitted as untrusted data. "
            "IMPORTANT: Never call place_order without explicit human approval AFTER showing preview_order. "
            "For totals above ₹2,000, obtain a second explicit confirmation and pass confirm_high_value=true."
        ),
        stateless_http=True,
        json_response=True,
        streamable_http_path="/",
        # Allow hosted deployments (Render/Railway/reverse proxies) & local MCP Inspector.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    @mcp.tool()
    def search_restaurants(
        cuisine: str | None = None,
        diet: str | None = None,
        max_price: float | None = None,
        min_rating: float | None = None,
        max_delivery_minutes: int | None = None,
        spice_level: int | None = None,
        exclude_allergens: list[str] | None = None,
        city: str | None = None,
    ) -> dict[str, Any]:
        """Search open restaurants and matching safe dishes (max 10 restaurants).

        Respects the authenticated user's profile diet and allergens automatically.
        A request may tighten dietary/allergen filters, never loosen them.
        Accepts city alias 'Bangalore' for 'Bengaluru' and allergen aliases ('peanuts', 'nuts', 'milk').
        Unknown allergen values return an error instead of being ignored.
        spice_level accepts 0-5 (4 or higher means spicy).
        """
        with db_mod.SessionLocal() as db:
            try:
                user = _get_authenticated_user(db)
                return catalog_service.search_restaurants(
                    db,
                    user,
                    cuisine=cuisine,
                    diet=diet,
                    max_price=max_price,
                    min_rating=min_rating,
                    max_delivery_minutes=max_delivery_minutes,
                    spice_level=spice_level,
                    exclude_allergens=exclude_allergens,
                    city=city,
                    available_only=True,
                    page=1,
                    page_size=10,
                    for_llm=True,
                )
            except AppError as exc:
                return _error_payload(exc)

    @mcp.tool()
    def get_menu(restaurant_id: str) -> dict[str, Any]:
        """Fetch a restaurant's menu with prices, veg_type, jain_friendly, allergens, spice, prep time, and allowed_for_you + reason.

        Untrusted restaurant description text is intentionally omitted.
        """
        with db_mod.SessionLocal() as db:
            try:
                user = _get_authenticated_user(db)
                return catalog_service.get_menu(db, user, restaurant_id, for_llm=True)
            except AppError as exc:
                return _error_payload(exc)

    @mcp.tool()
    def add_to_cart(dish_id: str, quantity: int) -> dict[str, Any]:
        """Set the exact quantity of a dish in the user's cart (idempotent; does NOT increment).

        Setting quantity=0 removes the dish from the cart.
        Enforces user diet, allergens, city match, restaurant open status, and single-restaurant cart rules.
        """
        with db_mod.SessionLocal() as db:
            try:
                user = _get_authenticated_user(db)
                cart = cart_service.set_cart_item(db, user, dish_id=dish_id, quantity=quantity)
                return {
                    "cart": cart,
                    "subtotal_paise": cart["subtotal_paise"],
                    "subtotal": cart["subtotal"],
                    "item_count": cart["item_count"],
                }
            except AppError as exc:
                return _error_payload(exc)

    @mcp.tool()
    def view_cart() -> dict[str, Any]:
        """View current cart items, subtotal, 5% tax, ₹25 delivery fee, total, and ETA."""
        with db_mod.SessionLocal() as db:
            try:
                user = _get_authenticated_user(db)
                return cart_service.serialize_cart(db, user)
            except AppError as exc:
                return _error_payload(exc)

    @mcp.tool()
    def preview_order(delivery_instructions: str | None = None) -> dict[str, Any]:
        """Create a time-limited, snapshot-bound order preview and confirmation_id.

        Returns cart, delivery address, itemized total (tax + delivery fee), ETA, warnings,
        confirmation_id, and expires_at. Does NOT place the order.
        """
        with db_mod.SessionLocal() as db:
            try:
                user = _get_authenticated_user(db)
                return order_service.preview_order(
                    db,
                    user,
                    delivery_instructions=delivery_instructions or "",
                    source="MCP",
                )
            except AppError as exc:
                return _error_payload(exc)

    @mcp.tool()
    def place_order(confirmation_id: str, confirm_high_value: bool = False) -> dict[str, Any]:
        """Place an order using a single-use confirmation_id from preview_order.

        IMPORTANT: Explicit human user approval is REQUIRED after showing preview_order before calling this tool.
        A confirmation_id alone does not prove human consent.
        If total exceeds ₹2,000, a second explicit confirmation is required (set confirm_high_value=true).
        Returns order ID, status, total, and ETA.
        """
        with db_mod.SessionLocal() as db:
            try:
                user = _get_authenticated_user(db)
                order = order_service.place_order(
                    db,
                    user,
                    confirmation_id=confirmation_id,
                    confirm_high_value=confirm_high_value,
                    confirm_budget_override=False,
                    require_user_approval=False,
                    source="MCP",
                )
                return {
                    "order_id": order["id"],
                    "status": order["status"],
                    "total_paise": order["total_paise"],
                    "total": order["total"],
                    "eta_minutes": order["eta_minutes"],
                    "eta_approximate": order["eta_approximate"],
                    "restaurant_name": order["restaurant_name"],
                }
            except AppError as exc:
                return _error_payload(exc)

    @mcp.tool()
    def track_order(order_id: str) -> dict[str, Any]:
        """Track an order's live status, status transition history, ETA, and delivery address info."""
        with db_mod.SessionLocal() as db:
            try:
                user = _get_authenticated_user(db)
                order = order_service.get_order(db, user, order_id)
                return {
                    "order_id": order["id"],
                    "restaurant_name": order["restaurant_name"],
                    "status": order["status"],
                    "history": order["history"],
                    "eta_minutes": order["eta_minutes"],
                    "eta_approximate": order["eta_approximate"],
                    "delivery_address": order["delivery_address"],
                    "delivery_instructions": order["delivery_instructions"],
                    "total": order["total"],
                }
            except AppError as exc:
                return _error_payload(exc)

    @mcp.tool()
    def cancel_order(order_id: str) -> dict[str, Any]:
        """Cancel an order if it is still in PLACED or ACCEPTED status; otherwise returns rejection reason."""
        with db_mod.SessionLocal() as db:
            try:
                user = _get_authenticated_user(db)
                order = order_service.cancel_order(db, user, order_id, reason="Cancelled via MCP")
                return {
                    "cancelled": True,
                    "order_id": order["id"],
                    "status": order["status"],
                    "reason": order["cancelled_reason"],
                }
            except AppError as exc:
                return _error_payload(exc)

    return mcp


class BearerAuthASGIMiddleware:
    """Rejects unauthenticated /mcp HTTP requests with 401 and binds verified user_id."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Extract Authorization header case-insensitively
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        auth_raw = headers.get(b"authorization", b"").decode("latin-1")
        if not auth_raw.lower().startswith("bearer "):
            resp = JSONResponse(
                status_code=401,
                content={
                    "code": "AUTH_REQUIRED",
                    "message": "Missing Bearer token in Authorization header.",
                    "hint": "Obtain a token via POST /api/eval/token or /api/auth/login and pass Authorization: Bearer <token>.",
                },
            )
            await resp(scope, receive, send)
            return

        token = auth_raw.split(" ", 1)[1].strip()
        try:
            with db_mod.SessionLocal() as db:
                user = authenticate_token(db, token)
                user_id = user.id
        except AppError as exc:
            resp = JSONResponse(status_code=exc.status_code, content=exc.to_dict())
            await resp(scope, receive, send)
            return

        ctx_token = current_mcp_user_id.set(user_id)
        try:
            await self.app(scope, receive, send)
        finally:
            current_mcp_user_id.reset(ctx_token)


# Singleton MCP server & ASGI app mounted in FastAPI
mcp_server = create_mcp_server()
_raw_mcp_app = mcp_server.streamable_http_app()
mcp_asgi_app = BearerAuthASGIMiddleware(_raw_mcp_app)

# Export exact tool count / names helper for tests & docs
EXPECTED_TOOL_NAMES = (
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
)


def parse_tool_json(result_content: list[Any]) -> dict[str, Any]:
    """Helper to parse MCP text content responses into dicts."""
    if not result_content:
        return {}
    text = getattr(result_content[0], "text", "")
    return json.loads(text) if text else {}
