# Architectural & Engineering Decisions

This log records assumptions and small implementation decisions made while building **Twiggy Genie**.

## Phase 1: Dataset, Schema & Seeding

1. **Database compatibility (PostgreSQL primary, SQLite local/test fallback).**
   - Production and Docker Compose run PostgreSQL 16 via `psycopg` v3 (`postgresql+psycopg://...`).
   - All SQLAlchemy models use portable types (`String`, `Integer`, `Float`, `Boolean`, `DateTime(timezone=True)`, `JSON`) so local development and automated test suites can also run against SQLite without Docker when a local Postgres daemon is not running.
   - `DATABASE_URL` defaults to `sqlite:///./twiggy_genie.db` when unset outside Docker so commands run cleanly out of the box, while `.env.example` and `docker-compose.yml` specify PostgreSQL explicitly.

2. **Money storage in integer paise.**
   - Dataset `dishes.json` stores prices in whole rupees (integers). On seed, `price_paise = int(round(price * 100))`.
   - Tax is `round(subtotal_paise * tax_rate_percent / 100)` using Python's integer half-up rounding (`(subtotal_paise * rate + 50) // 100`).
   - Default `TAX_RATE_PERCENT=5`, `DELIVERY_FEE_PAISE=2500` (₹25), `HIGH_VALUE_THRESHOLD_PAISE=200000` (₹2,000).

3. **Dataset source of truth & primary keys.**
   - JSON files (`restaurants.json`, `dishes.json`, `intents.json`) are the source of truth; CSV copies are ignored.
   - Original IDs (`R001`–`R120`, `D0001`–`D3000`) are kept as string primary keys.
   - `spice_level` accepts 0–5 (dataset README says 1–5, actual data contains 0–5).
   - `allergens` missing, `null`, or non-list is stored as `None` (unknown) rather than `[]`, and blocked for any user with allergies. `[]` means none declared.

4. **Allergen normalization & fish handling.**
   - Canonical set: `dairy, egg, gluten, peanut, shellfish, soy, tree_nut`.
   - Aliases mapped explicitly (`peanuts`/`groundnut`/`groundnuts` → `peanut`, `nuts`/`mixed_nuts` → `peanut` + `tree_nut`, `tree_nuts`/`almond`/`cashew`/`walnut`/`pistachio`/`hazelnut` → `tree_nut`, `milk`/`lactose`/`cream`/`butter`/`cheese`/`paneer`/`ghee`/`curd`/`yogurt` → `dairy`, `eggs` → `egg`, `wheat`/`maida`/`barley`/`rye` → `gluten`, `soya`/`soybean`/`tofu` → `soy`, `prawn`/`prawns`/`shrimp`/`crab`/`lobster`/`mussel`/`oyster`/`squid`/`calamari` → `shellfish`).
   - `fish` / `fishes` / `seafood`: handled specially — since the dataset has no `fish` allergen tag, we persist `fish` as a virtual restriction in the user's allergen list, block dishes matching fish keywords in the dish name OR belonging to restaurants with `cuisine == "Seafood"`, and include an explicit disclosure note that the dataset has no fish allergen tag.
   - Any other unknown allergen string is rejected with HTTP 400 / error code `UNKNOWN_ALLERGEN` rather than silently ignored.

5. **City normalization.**
   - Canonical cities: `Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune`.
   - `Bangalore` (case-insensitive) normalizes to `Bengaluru`; `New Delhi` normalizes to `Delhi`.

6. **Pinned dependency compatibility (Python 3.14).**
   - `requirements.txt` pins the exact stable versions verified working in this environment.

## Phase 2–3: Rules, Auth & Confirmation Security

7. **JWT revocation via `token_version`.**
   - `POST /api/auth/logout` increments `users.token_version`, invalidating previously issued tokens without requiring Redis.

8. **Eval user default coordinates.**
   - Users created via `POST /api/eval/token` start with `lat=None, lng=None` on their default address so ETA uses the average restaurant coordinates of their city and is explicitly flagged `eta_approximate: true`.

9. **Double-guarded atomic confirmation consumption.**
   - `place_order` uses `SELECT ... FOR UPDATE` on PostgreSQL AND an atomic conditional `UPDATE order_confirmations SET status='USED' WHERE id=... AND status='OPEN'` on all engines (including SQLite).
   - Losing concurrent threads guard any `INVALIDATED` transition with `WHERE status='OPEN'` so they cannot overwrite a winning `USED` status and reliably return `CONFIRMATION_USED`.

10. **Human approval gate.**
    - A `confirmation_id` prevents replay and tampering, but inside Genie `place_order` additionally requires `user_approved_at >= created_at` recorded by an explicit button click (`POST /api/orders/confirm-approval`) or clear `"yes"` reply *after* preview creation.

## Phase 4–7: MCP, Agent, Frontend & Evals

11. **Fresh `FastMCP` instance per app factory.**
    - `StreamableHTTPSessionManager.run()` can only be started once per instance; `create_app()` instantiates a fresh `FastMCP` server mounted at `/mcp` with `stateless_http=True`, `json_response=True`, and `BearerAuthASGIMiddleware`.

12. **Prompt injection defense by construction.**
    - `catalog_service` accepts `for_llm=True` and strips `restaurant.description` completely for both the Genie agent and remote MCP server.

13. **Honest offline fallback when `GEMINI_API_KEY` is absent.**
    - When `GEMINI_API_KEY` is not set, `agent_service` uses a deterministic DB-backed orchestrator running the exact same 8 service-layer tools (clearly labeled `mode: "deterministic_fallback"`), and `evals/run_evals.py` explicitly sets `live_llm_evals_run: false`.

