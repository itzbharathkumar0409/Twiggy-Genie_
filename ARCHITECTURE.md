# Twiggy Genie — Architecture

## High-Level Components

```mermaid
flowchart LR
    UI["Next.js Web App<br/>(App Router + SSE)"] -->|REST + Bearer JWT| API["FastAPI Backend"]
    UI -->|POST /api/chat/stream| API
    UI -->|GET /api/orders/stream| API
    EXT["External MCP Client<br/>(Inspector / Claude / Cursor)"] -->|Streamable HTTP + Bearer JWT| MCP["Remote MCP Server<br/>(/mcp, 8 tools)"]
    API --> SVC["Single Python Service Layer<br/>(rules.py + services/)"]
    MCP --> SVC
    AGENT["Genie Agent<br/>(LLMProvider + Tool Loop)"] --> SVC
    AGENT --> LLM["Gemini Provider<br/>(google-genai)"]
    SVC --> DB[("PostgreSQL 16<br/>(SQLAlchemy + Alembic)")]
    SIM["Background Order Simulator"] --> DB
    SIM -->|SSE OrderEventBus| UI
```

## Database Schema (14 Tables)

- **Identity & Safety:** `users`, `user_profiles`, `user_preferences`, `addresses`
- **Catalog (original dataset IDs):** `restaurants` (`R001`–`R120`), `dishes` (`D0001`–`D3000`)
- **Cart:** `carts` (unique per user, `version` counter), `cart_items` (unique `(cart_id, dish_id)`)
- **Orders & Security:** `orders`, `order_items`, `order_confirmations` (hashed token, snapshot-bound, expiry, approval timestamps), `order_status_history`
- **Agent Conversations:** `conversations` (persists `mentioned_allergens`, `strictest_diet`, `last_dish_id`, `pending_confirmation_id`), `conversation_messages`

All money is stored in integer **paise**. All user-owned queries are scoped strictly by the authenticated `user.id`.

## Order Confirmation & Concurrency Design

```mermaid
sequenceDiagram
    participant U as User (UI)
    participant A as Genie Agent
    participant S as OrderService
    participant DB as PostgreSQL/SQLite

    A->>S: preview_order()
    S->>DB: Insert order_confirmations (SHA-256 hash, OPEN, version=N, TTL=10m)
    S-->>U: confirmation_required card (subtotal, 5% tax, ₹25 fee, total, warnings)
    U->>S: Click "Place order" -> approve_confirmation()
    S->>DB: Set user_approved_at = now()
    U->>S: place_order(confirmation_id, confirm_high_value?)
    S->>DB: Lock row (FOR UPDATE) & verify owner/expiry/cart version/address/safety/price/budget
    S->>DB: Atomic UPDATE status='USED' WHERE status='OPEN' (rowcount == 1)
    S->>DB: Insert orders + order_items + history(PLACED), clear cart
    S-->>U: 201 Created (order_id, PLACED, ETA)
```

## Prompt Injection Defence (Defense in Depth)

1. **Data Stripping:** `catalog_service` omits `restaurant.description` whenever `for_llm=True` (used by both Genie agent and remote MCP server).
2. **Structured Separation:** Tool outputs are passed strictly as structured `function_response` payloads, never concatenated into system instructions.
3. **Least-Privilege Tools:** No tool exists to edit delivery addresses or record human approval.
4. **Post-Preview Approval Gate:** Inside Genie, `place_order` requires `user_approved_at >= confirmation.created_at` stored server-side.
5. **Escaped Rendering:** Next.js UI renders all strings via React text nodes (no `dangerouslySetInnerHTML`).

## Deployment

- **Frontend:** Vercel (`frontend/`, HTTPS, `NEXT_PUBLIC_API_URL`)
- **Backend & MCP:** Render or Railway (`backend/Dockerfile`, HTTPS, restricted `FRONTEND_URL` CORS)
- **Database:** Neon or Supabase PostgreSQL (`postgresql+psycopg://...`)
