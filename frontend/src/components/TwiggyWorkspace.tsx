"use client";

import { useCallback, useEffect, useState } from "react";
import { api, API_URL, formatRupees } from "@/lib/api";
import { CartDrawer } from "@/components/CartDrawer";
import { EvalView } from "@/components/EvalView";
import { ExploreView } from "@/components/ExploreView";
import { GenieView } from "@/components/GenieView";
import { OrdersView } from "@/components/OrdersView";
import { ProfileView } from "@/components/ProfileView";
import type { Cart, DatasetSummary, Order, UserProfile } from "@/lib/types";

type TabKey = "explore" | "genie" | "orders" | "evaluate" | "profile";

const EMPTY_CART: Cart = {
  cart_id: "",
  version: 0,
  restaurant: null,
  items: [],
  item_count: 0,
  subtotal_paise: 0,
  subtotal: 0,
  tax_paise: 0,
  tax: 0,
  delivery_fee_paise: 0,
  delivery_fee: 0,
  total_paise: 0,
  total: 0,
  requires_high_value_confirm: false,
  default_budget_paise: null,
  exceeds_default_budget: false,
  eta_minutes: null,
  eta_approximate: false,
};

const NAV_ITEMS: Array<{ key: TabKey; label: string }> = [
  { key: "explore", label: "Explore" },
  { key: "genie", label: "Genie" },
  { key: "orders", label: "Orders" },
  { key: "evaluate", label: "Evaluate" },
  { key: "profile", label: "Profile" },
];

export function TwiggyWorkspace() {
  const [activeTab, setActiveTab] = useState<TabKey>("explore");
  const [summary, setSummary] = useState<DatasetSummary | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [cart, setCart] = useState<Cart>(EMPTY_CART);
  const [cartOpen, setCartOpen] = useState(false);
  const [genieSeedPrompt, setGenieSeedPrompt] = useState<string | undefined>(
    undefined
  );
  const [toast, setToast] = useState<string | null>(null);

  const showToast = useCallback((message: string) => {
    setToast(message);
    window.setTimeout(() => {
      setToast((cur) => (cur === message ? null : cur));
    }, 3600);
  }, []);

  useEffect(() => {
    api.datasetSummary().then(setSummary).catch(() => {});
    const saved = window.localStorage.getItem("twiggy_token");
    if (saved) {
      Promise.all([api.getProfile(saved), api.getCart(saved)])
        .then(([p, c]) => {
          setToken(saved);
          setUser(p);
          setCart(c);
        })
        .catch(() => {
          window.localStorage.removeItem("twiggy_token");
        });
    }
  }, []);

  // Live SSE updates for active order status changes
  useEffect(() => {
    if (!token) return;
    const es = new EventSource(
      `${API_URL}/api/orders/stream?token=${encodeURIComponent(token)}`
    );
    es.addEventListener("order_status", (e) => {
      try {
        const evt = JSON.parse((e as MessageEvent).data);
        showToast(
          `Order update: ${String(evt.to_status).replaceAll("_", " ")}`
        );
      } catch {
        // ignore heartbeat parse error
      }
    });
    return () => es.close();
  }, [token, showToast]);

  function handleAuth(nextToken: string, nextUser: UserProfile) {
    window.localStorage.setItem("twiggy_token", nextToken);
    setToken(nextToken);
    setUser(nextUser);
    api.getCart(nextToken).then(setCart).catch(() => {});
    showToast(`Signed in as ${nextUser.name}.`);
    setActiveTab("explore");
  }

  async function handleLogout() {
    if (token) {
      await api.logout(token).catch(() => {});
    }
    window.localStorage.removeItem("twiggy_token");
    setToken(null);
    setUser(null);
    setCart(EMPTY_CART);
    showToast("Signed out.");
  }

  function handleOrderPlaced(order: Order) {
    showToast(
      `Order #${order.id.slice(0, 8)} placed for ${formatRupees(order.total_paise)}.`
    );
    setActiveTab("orders");
  }

  function goToGenie(seedPrompt?: string) {
    if (seedPrompt) setGenieSeedPrompt(seedPrompt);
    setActiveTab("genie");
  }

  return (
    <div className="flex min-h-screen flex-col bg-[#FAF8F5] text-[#1C1917]">
      {/* Strict 3-zone Top Bar */}
      <header className="sticky top-0 z-30 border-b border-[#E7E2D9] bg-[#FAF8F5]/95 backdrop-blur-sm">
        <div className="mx-auto flex h-16 max-w-[1200px] items-center justify-between gap-8 px-4 sm:px-6">
          <button
            type="button"
            onClick={() => setActiveTab("explore")}
            className="font-display text-xl font-bold tracking-tight text-[#1C1917] whitespace-nowrap shrink-0"
          >
            Twiggy Genie
          </button>

          <nav className="hidden md:flex items-center gap-6" aria-label="Primary">
            {NAV_ITEMS.map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() => setActiveTab(item.key)}
                className={`border-b-2 py-1 text-sm font-medium transition-colors whitespace-nowrap shrink-0 ${
                  activeTab === item.key
                    ? "border-[#D97706] text-[#1C1917]"
                    : "border-transparent text-[#57534E] hover:text-[#1C1917]"
                }`}
              >
                {item.label}
              </button>
            ))}
          </nav>

          <button
            type="button"
            onClick={() => setCartOpen(true)}
            className="rounded-lg bg-[#1C1917] px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-[#292524] whitespace-nowrap shrink-0 tabular-nums"
          >
            Cart{cart.item_count > 0 ? ` (${cart.item_count})` : ""}
          </button>
        </div>

        {/* Mobile nav */}
        <nav
          className="flex items-center gap-4 overflow-x-auto border-t border-[#E7E2D9] px-4 py-2 md:hidden"
          aria-label="Mobile"
        >
          {NAV_ITEMS.map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => setActiveTab(item.key)}
              className={`text-xs font-medium whitespace-nowrap shrink-0 ${
                activeTab === item.key ? "text-[#B45309]" : "text-[#57534E]"
              }`}
            >
              {item.label}
            </button>
          ))}
        </nav>
      </header>

      <main className="mx-auto w-full max-w-[1200px] flex-1 px-4 py-8 sm:px-6 sm:py-10">
        {toast && (
          <div className="mb-6 rounded-lg border border-[#D97706]/30 bg-[#FEF3C7] px-4 py-2.5 text-sm text-[#92400E]">
            {toast}
          </div>
        )}

        {activeTab === "explore" && (
          <ExploreView
            summary={summary}
            user={user}
            token={token}
            onCartChange={setCart}
            onOpenCart={() => setCartOpen(true)}
            onGoToGenie={goToGenie}
            onGoToProfile={() => setActiveTab("profile")}
            onToast={showToast}
          />
        )}

        {activeTab === "genie" && (
          <GenieView
            user={user}
            token={token}
            initialPrompt={genieSeedPrompt}
            onConsumePrompt={() => setGenieSeedPrompt(undefined)}
            onCartChange={setCart}
            onOrderPlaced={handleOrderPlaced}
            onGoToProfile={() => setActiveTab("profile")}
            onToast={showToast}
          />
        )}

        {activeTab === "orders" && (
          <OrdersView
            user={user}
            token={token}
            onGoToProfile={() => setActiveTab("profile")}
            onToast={showToast}
          />
        )}

        {activeTab === "evaluate" && <EvalView />}

        {activeTab === "profile" && (
          <ProfileView
            summary={summary}
            user={user}
            token={token}
            onAuth={handleAuth}
            onLogout={() => void handleLogout()}
            onUserUpdated={setUser}
          />
        )}
      </main>

      <footer className="border-t border-[#E7E2D9] bg-white">
        <div className="mx-auto flex max-w-[1200px] flex-col gap-2 px-4 py-6 text-xs text-[#57534E] sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <p>
            Twiggy Genie ·{" "}
            {summary
              ? `${summary.restaurants} restaurants, ${summary.dishes.toLocaleString()} dishes, ${summary.intents} intents`
              : "Official dataset loaded"}
          </p>
          <p>
            FastAPI + SQLAlchemy ({summary?.storage_mode || "db"}) · Remote MCP{" "}
            <span className="font-mono">/mcp/</span>
          </p>
        </div>
      </footer>

      <CartDrawer
        open={cartOpen}
        onClose={() => setCartOpen(false)}
        user={user}
        token={token}
        cart={cart}
        onCartChange={setCart}
        onOrderPlaced={handleOrderPlaced}
        onGoToProfile={() => setActiveTab("profile")}
      />
    </div>
  );
}
