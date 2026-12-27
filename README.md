# Twiggy Genie — AI Food-Ordering Platform

**Core principle:** *The LLM suggests, the backend decides.* Every dietary, allergen, city, closed-restaurant, budget, and confirmation rule lives in one Python service layer (`backend/app/rules.py` + `services/`) shared identically by the REST API, remote MCP server (`/mcp/`), and Genie AI agent.

## Project Structure

```
├── backend/
│   ├── app/
│   │   ├── api/            # REST endpoints + SSE chat & order status streams
│   │   ├── llm/            # Provider interface + Gemini implementation
│   │   ├── services/       # Auth, catalog, cart, order, simulator, agent
│   │   ├── rules.py        # SINGLE SOURCE OF TRUTH for safety & business rules
│   │   ├── models.py       # 14 SQLAlchemy ORM tables
│   │   └── main.py         # FastAPI app mounting remote MCP at /mcp
│   ├── mcp_server/
│   │   └── server.py       # Remote Streamable HTTP MCP server (exact 8 tools)
│   ├── alembic/            # Database migrations
│   └── tests/              # Phase 1–5 pytest suites
├── frontend/               # Next.js (App Router), TypeScript, Tailwind, SSE
├── dataset/                # twiggy_genie_v1 JSON dataset (source of truth)
├── scripts/                # download_dataset.py, validate_dataset.py, seed_database.py
├── evals/                  # run_evals.py (all 40 intents) + report.json
├── docs/DECISIONS.md       # Assumptions & engineering decisions
├── ARCHITECTURE.md         # System architecture & security design
└── docker-compose.yml      # PostgreSQL 16 + backend/MCP + Next.js frontend
```

## Quick Start (Local Development)

### 1. Configure environment

```bash
cp .env.example .env
# Optional: set GEMINI_API_KEY in .env for live Gemini tool calling.
# Leave DATABASE_URL unset outside Docker for SQLite fallback, or point to PostgreSQL.
```

### 2. Download, validate, migrate, and seed

```bash
pip install -r backend/requirements.txt
python scripts/download_dataset.py
python scripts/validate_dataset.py

cd backend
python -m alembic upgrade head
cd ..
python scripts/seed_database.py
```

Running `python scripts/seed_database.py` a second time is idempotent (`inserted: 0, updated: 0`).

### 3. Run the backend (REST + Remote MCP)

```bash
cd backend
uvicorn app.main:app --reload --port 8000
```

- Health: `http://localhost:8000/health`
- OpenAPI docs: `http://localhost:8000/docs`
- Remote MCP endpoint (Streamable HTTP): `http://localhost:8000/mcp/`

### 4. Run the Next.js frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

### 5. Run with Docker Compose (PostgreSQL 16)

```bash
docker compose up --build
```

## Eval Token (Mandatory Contract)

Create an isolated user and receive a JWT accepted by both REST and MCP:

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bangalore","budget":500}'
```

Response:

```json
{"token":"eyJhbG..."}
```

Pass the token on every REST and MCP request:

```bash
Authorization: Bearer <token>
```

## Connecting to the Remote MCP Server

The server implements **Streamable HTTP** at `http://localhost:8000/mcp/` and exposes **exactly 8 tools**:
`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

### MCP Inspector

```bash
npx @modelcontextprotocol/inspector
```

1. Select transport **Streamable HTTP**.
2. URL: `http://localhost:8000/mcp/`
3. Add Header: `Authorization: Bearer <token>`
4. Click **Connect** → **List Tools** (8 tools appear).

### Cursor (`~/.cursor/mcp.json` or `.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8000/mcp/",
      "headers": {
        "Authorization": "Bearer YOUR_TOKEN_HERE"
      }
    }
  }
}
```

### Claude Desktop (`claude_desktop_config.json`)

Claude Desktop connects to remote HTTP MCP servers with Bearer headers via `mcp-remote`:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "http://localhost:8000/mcp/",
        "--header",
        "Authorization: Bearer YOUR_TOKEN_HERE"
      ]
    }
  }
}
```

> **Security limit note:** A `confirmation_id` from `preview_order` prevents replay, expiry, and cart-tampering, **but is not proof of human consent** for external MCP clients because an autonomous LLM can call `preview_order` and `place_order` back to back. In the Genie web app, `place_order` is strictly rejected with `USER_APPROVAL_REQUIRED` unless an explicit human approval (button click or clear `"yes"` message) was recorded *after* preview creation.

## Running Tests & Evals

```bash
python -m pytest backend/tests -v
python evals/run_evals.py
```

When `GEMINI_API_KEY` is not set, `evals/run_evals.py` executes the deterministic agent harness against real database state and explicitly records `"live_llm_evals_run": false` in `evals/report.json`.

## Guardrails Summary

- **Diet enforcement:** `veg`, `eggetarian`, `jain`, `nonveg` applied server-side; chat messages can only tighten restrictions, never loosen them.
- **Allergen enforcement:** Aliases normalized (`peanuts`→`peanut`, `nuts`→`peanut`+`tree_nut`, `milk`→`dairy`). Unknown allergens rejected (`UNKNOWN_ALLERGEN`). Missing/invalid dish allergen fields (`None`) blocked for users with allergies. Fish allergy blocks fish-named dishes and Seafood-cuisine restaurants and discloses that the dataset lacks a dedicated `fish` tag.
- **Prompt injection defence:** Restaurant `description` is **never** sent to the LLM or MCP tool outputs (`for_llm=True`). UI renders text strictly escaped. Agent has no tool to modify addresses or approve orders.
- **Money & Confirmation:** Integer paise storage. `total = subtotal + 5% tax + ₹25 fee`. Single-use hashed confirmation IDs bound to user, cart version, snapshot, address, and total. Atomic conditional update guarantees exactly one concurrent `place_order` succeeds. Orders above ₹2,000 require second explicit confirmation.
- **Lifecycle:** `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` with background simulator and SSE push updates. Cancellation allowed only from `PLACED` or `ACCEPTED`.

## Deployment Plan

- **Database:** Neon or Supabase PostgreSQL (`DATABASE_URL=postgresql+psycopg://...`).
- **Backend + MCP:** Render or Railway Docker service built from `backend/Dockerfile`, with `JWT_SECRET`, `DATABASE_URL`, `FRONTEND_URL` (restricted CORS), and optional `GEMINI_API_KEY`.
- **Frontend:** Vercel pointing at `frontend/` with `NEXT_PUBLIC_API_URL` set to the hosted HTTPS backend URL.
