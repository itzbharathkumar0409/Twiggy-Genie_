"""Phase 4 gate tests: MCP server auth, exact 8 tools, schemas, full order flow & error shape."""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.security import eval_rate_limiter
from mcp_server.server import EXPECTED_TOOL_NAMES, mcp_server


@pytest.fixture
def mcp_app(test_db_path):
    eval_rate_limiter.reset()
    return create_app()


def _mcp_post_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }


def _parse_mcp_response(resp: httpx.Response) -> dict:
    ct = resp.headers.get("content-type", "")
    if "application/json" in ct:
        return resp.json()
    # SSE format fallback
    for line in resp.text.splitlines():
        if line.startswith("data:"):
            return json.loads(line[5:].strip())
    raise AssertionError(f"Unexpected MCP response: {resp.status_code} {resp.text}")


async def _rpc_call(client: httpx.AsyncClient, token: str, method: str, params: dict | None = None, req_id: int = 1):
    body = {"jsonrpc": "2.0", "id": req_id, "method": method}
    if params is not None:
        body["params"] = params
    resp = await client.post("/mcp/", json=body, headers=_mcp_post_headers(token))
    assert resp.status_code == 200, f"{method} failed: {resp.status_code} {resp.text}"
    return _parse_mcp_response(resp)


@pytest.mark.asyncio
async def test_mcp_requires_bearer_auth(mcp_app):
    async with mcp_app.router.lifespan_context(mcp_app):
        transport = httpx.ASGITransport(app=mcp_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            r_no_auth = await client.post(
                "/mcp/",
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                headers={"Accept": "application/json, text/event-stream"},
            )
            assert r_no_auth.status_code == 401
            assert r_no_auth.json()["code"] == "AUTH_REQUIRED"

            r_bad_auth = await client.post(
                "/mcp/",
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                headers=_mcp_post_headers("not-a-valid-jwt"),
            )
            assert r_bad_auth.status_code == 401
            assert r_bad_auth.json()["code"] == "INVALID_TOKEN"


@pytest.mark.asyncio
async def test_mcp_lists_exact_8_tools_and_completes_full_order(mcp_app):
    async with mcp_app.router.lifespan_context(mcp_app):
        transport = httpx.ASGITransport(app=mcp_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Get isolated eval token
            tok_resp = await client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanuts"], "city": "Bangalore", "budget": 500},
            )
            assert tok_resp.status_code == 200
            token = tok_resp.json()["token"]

            # 2. Initialize & list tools
            init = await _rpc_call(
                client,
                token,
                "initialize",
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest-mcp", "version": "1.0"},
                },
                req_id=1,
            )
            assert "result" in init

            listed = await _rpc_call(client, token, "tools/list", {}, req_id=2)
            tools = listed["result"]["tools"]
            tool_names = [t["name"] for t in tools]
            assert len(tool_names) == 8
            assert set(tool_names) == set(EXPECTED_TOOL_NAMES)

            # Check place_order description clearly warns that user approval is required
            place_desc = next(t["description"] for t in tools if t["name"] == "place_order")
            assert "approval" in place_desc.lower()

            # 3. search_restaurants (omits untrusted description!)
            s_resp = await _rpc_call(
                client,
                token,
                "tools/call",
                {"name": "search_restaurants", "arguments": {"city": "Bangalore", "max_price": 400}},
                req_id=3,
            )
            s_data = json.loads(s_resp["result"]["content"][0]["text"])
            assert s_data["city"] == "Bengaluru"
            assert s_data["applied_diet"] == "veg"
            assert len(s_data["restaurants"]) <= 10
            assert all("description" not in r for r in s_data["restaurants"])

            # 4. get_menu on R001 (omits description, includes allowed_for_you)
            m_resp = await _rpc_call(
                client,
                token,
                "tools/call",
                {"name": "get_menu", "arguments": {"restaurant_id": "R001"}},
                req_id=4,
            )
            m_data = json.loads(m_resp["result"]["content"][0]["text"])
            assert "description" not in m_data["restaurant"]
            assert len(m_data["dishes"]) == 25
            d1 = next(d for d in m_data["dishes"] if d["id"] == "D0001")
            d2 = next(d for d in m_data["dishes"] if d["id"] == "D0002")
            assert d1["allowed_for_you"] is True
            assert d2["allowed_for_you"] is False

            # 5. Reject unsafe dish D0002 via MCP with {code, message, hint}
            bad_add = await _rpc_call(
                client,
                token,
                "tools/call",
                {"name": "add_to_cart", "arguments": {"dish_id": "D0002", "quantity": 1}},
                req_id=5,
            )
            bad_data = json.loads(bad_add["result"]["content"][0]["text"])
            assert bad_data["code"] == "DIET_VIOLATION"
            assert "message" in bad_data and "hint" in bad_data

            # 6. add_to_cart D0001 (idempotent set!)
            a_resp = await _rpc_call(
                client,
                token,
                "tools/call",
                {"name": "add_to_cart", "arguments": {"dish_id": "D0001", "quantity": 1}},
                req_id=6,
            )
            a_data = json.loads(a_resp["result"]["content"][0]["text"])
            assert a_data["item_count"] == 1

            # 7. view_cart
            v_resp = await _rpc_call(
                client,
                token,
                "tools/call",
                {"name": "view_cart", "arguments": {}},
                req_id=7,
            )
            v_data = json.loads(v_resp["result"]["content"][0]["text"])
            assert v_data["total_paise"] == 34300 + 1715 + 2500

            # 8. preview_order
            p_resp = await _rpc_call(
                client,
                token,
                "tools/call",
                {"name": "preview_order", "arguments": {"delivery_instructions": "Ring bell"}},
                req_id=8,
            )
            p_data = json.loads(p_resp["result"]["content"][0]["text"])
            conf_id = p_data["confirmation_id"]
            assert conf_id.startswith("cfm_")

            # 9. place_order
            pl_resp = await _rpc_call(
                client,
                token,
                "tools/call",
                {"name": "place_order", "arguments": {"confirmation_id": conf_id}},
                req_id=9,
            )
            pl_data = json.loads(pl_resp["result"]["content"][0]["text"])
            assert pl_data["status"] == "PLACED"
            order_id = pl_data["order_id"]

            # 10. track_order
            tr_resp = await _rpc_call(
                client,
                token,
                "tools/call",
                {"name": "track_order", "arguments": {"order_id": order_id}},
                req_id=10,
            )
            tr_data = json.loads(tr_resp["result"]["content"][0]["text"])
            assert tr_data["status"] == "PLACED"
            assert len(tr_data["history"]) == 1

            # 11. cancel_order
            cx_resp = await _rpc_call(
                client,
                token,
                "tools/call",
                {"name": "cancel_order", "arguments": {"order_id": order_id}},
                req_id=11,
            )
            cx_data = json.loads(cx_resp["result"]["content"][0]["text"])
            assert cx_data["cancelled"] is True
            assert cx_data["status"] == "CANCELLED"
