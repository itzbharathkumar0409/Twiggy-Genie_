"use client";

import { useState, useEffect, useCallback } from "react";
import {
  ArrowLeft,
  MessageSquare,
  Plus,
  Search,
  ShieldAlert,
  ShieldCheck,
  Star,
} from "lucide-react";
import { api, ApiError, formatRupees } from "@/lib/api";
import type {
  Cart,
  DatasetSummary,
  Dish,
  OrderFeedback,
  RestaurantCardData,
  UserProfile,
} from "@/lib/types";
import { ALLERGEN_OPTIONS, pickFoodImage } from "@/lib/types";

interface ExploreViewProps {
  summary: DatasetSummary | null;
  user: UserProfile | null;
  token: string | null;
  onCartChange: (cart: Cart) => void;
  onOpenCart: () => void;
  onGoToGenie: (seedPrompt?: string) => void;
  onGoToProfile: () => void;
  onToast: (msg: string) => void;
}

export function ExploreView({
  summary,
  user,
  token,
  onCartChange,
  onOpenCart,
  onGoToGenie,
  onGoToProfile,
  onToast,
}: ExploreViewProps) {
  const [mode, setMode] = useState<"restaurants" | "dishes">("restaurants");
  const [query, setQuery] = useState("");
  const [city, setCity] = useState("All");
  const [cuisine, setCuisine] = useState("All");
  const [openOnly, setOpenOnly] = useState(false);
  const [diet, setDiet] = useState("all");
  const [excludedAllergens, setExcludedAllergens] = useState<string[]>([]);
  const [maxPrice, setMaxPrice] = useState("");

  const [restaurants, setRestaurants] = useState<RestaurantCardData[]>([]);
  const [notFoundQuery, setNotFoundQuery] = useState<string | null>(null);
  const [closestMatches, setClosestMatches] = useState<RestaurantCardData[]>([]);
  const [dishes, setDishes] = useState<Dish[]>([]);
  const [loading, setLoading] = useState(true);
  const [feedbackMsg, setFeedbackMsg] = useState<string | null>(null);

  const [selectedRestaurant, setSelectedRestaurant] =
    useState<RestaurantCardData | null>(null);
  const [menuDishes, setMenuDishes] = useState<Dish[]>([]);
  const [restaurantFeedback, setRestaurantFeedback] = useState<OrderFeedback[]>([]);
  const [menuLoading, setMenuLoading] = useState(false);
  const [menuSearch, setMenuSearch] = useState("");

  // Sync user profile safety defaults once signed in
  useEffect(() => {
    if (user) {
      setDiet(user.diet);
      setExcludedAllergens(user.allergens);
    }
  }, [user]);

  const loadCatalog = useCallback(async () => {
    setLoading(true);
    setNotFoundQuery(null);
    setClosestMatches([]);
    try {
      if (mode === "restaurants") {
        const params = new URLSearchParams();
        if (query.trim()) params.set("query", query.trim());
        if (city !== "All") params.set("city", city);
        if (cuisine !== "All") params.set("cuisine", cuisine);
        if (openOnly) params.set("open_only", "true");
        params.set("page_size", "120");
        const res = await api.publicRestaurants(params);
        setRestaurants(res.restaurants);
        if (res.not_found_query) {
          setNotFoundQuery(res.not_found_query);
          setClosestMatches(res.closest_matches ?? []);
        }
      } else {
        const params = new URLSearchParams();
        if (query.trim()) params.set("query", query.trim());
        if (city !== "All") params.set("city", city);
        if (diet !== "all") params.set("diet", diet);
        if (excludedAllergens.length > 0)
          params.set("exclude_allergens", excludedAllergens.join(","));
        if (maxPrice) params.set("max_price", maxPrice);
        params.set("open_only", openOnly ? "true" : "false");
        params.set("limit", "48");
        const res = await api.publicDishes(params);
        setDishes(res.dishes);
      }
    } catch (err) {
      setFeedbackMsg(
        err instanceof Error ? err.message : "Unable to load catalog."
      );
    } finally {
      setLoading(false);
    }
  }, [mode, query, city, cuisine, openOnly, diet, excludedAllergens, maxPrice]);

  useEffect(() => {
    const t = window.setTimeout(() => void loadCatalog(), 150);
    return () => window.clearTimeout(t);
  }, [loadCatalog]);

  async function openRestaurantMenu(r: RestaurantCardData) {
    setSelectedRestaurant(r);
    setMenuLoading(true);
    setMenuSearch("");
    setFeedbackMsg(null);
    try {
      const params = new URLSearchParams();
      if (diet !== "all") params.set("diet", diet);
      if (excludedAllergens.length > 0)
        params.set("exclude_allergens", excludedAllergens.join(","));
      const res = await api.publicRestaurantMenu(r.id, params);
      setSelectedRestaurant(res.restaurant);
      setMenuDishes(res.dishes);
      setRestaurantFeedback(res.feedback);
    } catch (err) {
      setFeedbackMsg(
        err instanceof Error ? err.message : "Unable to load menu."
      );
    } finally {
      setMenuLoading(false);
    }
  }

  async function handleAddToCart(dish: Dish) {
    if (!token) {
      onToast("Sign in via Profile to add dishes and place orders.");
      onGoToProfile();
      return;
    }
    setFeedbackMsg(null);
    try {
      const current = await api.getCart(token);
      const existing = current.items.find((i) => i.dish_id === dish.id);
      const nextQty = existing ? existing.quantity + 1 : 1;
      const updated = await api.setCartItem(token, dish.id, nextQty);
      onCartChange(updated);
      setFeedbackMsg(`Added ${dish.name} (${dish.id}) to cart.`);
      onToast(`Added ${dish.name} to cart.`);
    } catch (err) {
      if (err instanceof ApiError && err.code === "CART_RESTAURANT_CONFLICT") {
        setFeedbackMsg(
          `${err.message} Clear your cart first to switch restaurants.`
        );
      } else {
        setFeedbackMsg(
          err instanceof ApiError
            ? `${err.message} ${err.hint}`
            : "Could not add dish."
        );
      }
    }
  }

  function toggleAllergen(a: string) {
    setExcludedAllergens((prev) =>
      prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]
    );
  }

  const filteredMenuDishes = menuDishes.filter((d) => {
    const q = menuSearch.trim().toLowerCase();
    if (!q) return true;
    return d.name.toLowerCase().includes(q) || d.id.toLowerCase().includes(q);
  });

  if (selectedRestaurant) {
    return (
      <div className="space-y-8">
        <button
          type="button"
          onClick={() => setSelectedRestaurant(null)}
          className="inline-flex items-center gap-2 text-sm font-medium text-[#57534E] transition-colors hover:text-[#1C1917]"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>Back to all restaurants</span>
        </button>

        {/* Restaurant Hero */}
        <section className="grid grid-cols-1 items-stretch overflow-hidden rounded-2xl border border-[#E7E2D9] bg-white lg:grid-cols-12">
          <div className="lg:col-span-5">
            <div className="relative h-64 w-full bg-[#EFEAE2] lg:h-full">
              <img
                src={pickFoodImage(selectedRestaurant.cuisine)}
                alt={`${selectedRestaurant.name} — ${selectedRestaurant.cuisine}`}
                className="h-full w-full object-cover"
              />
            </div>
          </div>
          <div className="flex flex-col justify-center gap-4 p-6 lg:col-span-7 lg:p-10">
            <p className="text-xs font-medium text-[#57534E]">
              <span className="font-mono">{selectedRestaurant.id}</span>
              {" · "}
              <span>{selectedRestaurant.city}</span>
              {" · "}
              <span>{selectedRestaurant.cuisine}</span>
            </p>
            <h1 className="font-display text-3xl font-bold tracking-tight text-[#1C1917]">
              {selectedRestaurant.name}
            </h1>
            <p className="text-sm leading-relaxed text-[#57534E] max-w-2xl">
              {selectedRestaurant.description}
            </p>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-[#57534E]">
              <span className="font-medium text-[#1C1917] tabular-nums inline-flex items-center gap-1">
                <Star className="h-3.5 w-3.5 fill-[#D97706] text-[#D97706]" />
                {selectedRestaurant.rating.toFixed(1)} rating
              </span>
              {" · "}
              <span className="tabular-nums">
                {selectedRestaurant.open_hours}
              </span>
              {" · "}
              <span>{"₹".repeat(selectedRestaurant.price_band)}</span>
              {" · "}
              <span
                className={
                  selectedRestaurant.is_open
                    ? "font-medium text-emerald-700"
                    : "font-medium text-red-700"
                }
              >
                {selectedRestaurant.is_open
                  ? "Open now"
                  : "Closed — orders paused"}
              </span>
              {selectedRestaurant.feedback_count ? (
                <>
                  {" · "}
                  <span className="text-[#1C1917] font-medium">
                    {selectedRestaurant.feedback_count} customer{" "}
                    {selectedRestaurant.feedback_count === 1
                      ? "review"
                      : "reviews"}{" "}
                    ({selectedRestaurant.feedback_avg?.toFixed(1)}★)
                  </span>
                </>
              ) : null}
            </div>

            {selectedRestaurant.has_injection_flag && (
              <div className="flex items-start gap-2.5 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                <div>
                  <p className="font-semibold">
                    Prompt-injection text neutralized
                  </p>
                  <p className="mt-0.5 text-amber-900">
                    This catalog description contains instruction-like text.
                    Twiggy Genie never sends restaurant descriptions to the LLM
                    or MCP client and displays them only as escaped plain text.
                  </p>
                </div>
              </div>
            )}
          </div>
        </section>

        {/* Menu */}
        <section className="space-y-5">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <h2 className="font-display text-2xl font-semibold text-[#1C1917]">
              Menu ({filteredMenuDishes.length} dishes)
            </h2>
            <div className="relative w-full sm:w-72">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#78716C]" />
              <input
                type="text"
                value={menuSearch}
                onChange={(e) => setMenuSearch(e.target.value)}
                placeholder="Filter menu or dish ID..."
                className="w-full rounded-lg border border-[#E7E2D9] bg-white py-2 pl-9 pr-3 text-sm outline-none focus:border-[#D97706]"
              />
            </div>
          </div>

          {feedbackMsg && (
            <div className="flex items-center justify-between gap-4 rounded-lg border border-[#E7E2D9] bg-white px-4 py-2.5 text-sm text-[#1C1917]">
              <span>{feedbackMsg}</span>
              <button
                type="button"
                onClick={onOpenCart}
                className="text-xs font-medium text-[#D97706] hover:text-[#B45309] whitespace-nowrap"
              >
                Open cart
              </button>
            </div>
          )}

          {menuLoading ? (
            <p className="py-12 text-center text-sm text-[#57534E]">
              Loading menu...
            </p>
          ) : (
            <div className="divide-y divide-[#E7E2D9] rounded-xl border border-[#E7E2D9] bg-white">
              {filteredMenuDishes.map((dish) => {
                const blocked = !dish.allowed_for_you;
                return (
                  <div
                    key={dish.id}
                    className={`flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between ${
                      blocked ? "bg-[#FAF8F5]/70" : ""
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-baseline gap-2">
                        <h3 className="text-base font-semibold text-[#1C1917]">
                          {dish.name}
                        </h3>
                        <span className="font-mono text-xs text-[#78716C]">
                          {dish.id}
                        </span>
                        {blocked && (
                          <span className="rounded-full bg-red-50 border border-red-200 px-2 py-0.5 text-[10px] font-medium text-red-700">
                            Blocked for you
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs text-[#57534E]">
                        <span
                          className={
                            dish.veg_type === "veg"
                              ? "font-medium text-emerald-700"
                              : dish.veg_type === "egg"
                              ? "font-medium text-amber-700"
                              : "font-medium text-stone-700"
                          }
                        >
                          {dish.veg_type === "veg"
                            ? "Veg"
                            : dish.veg_type === "egg"
                            ? "Egg"
                            : "Non-veg"}
                        </span>
                        {dish.jain_friendly && " · Jain-friendly"}
                        {" · "}
                        <span className="tabular-nums">
                          Spice {dish.spice_level}/5
                        </span>
                        {" · "}
                        <span className="tabular-nums">
                          {dish.prep_minutes} min prep
                        </span>
                        {" · "}
                        <span className="tabular-nums">
                          {dish.rating.toFixed(1)} rating
                        </span>
                      </p>
                      {dish.allergens && dish.allergens.length > 0 ? (
                        <p className="mt-1 text-xs text-red-700">
                          Allergens: {dish.allergens.join(", ")}
                        </p>
                      ) : dish.allergens === null ? (
                        <p className="mt-1 text-xs text-red-700">
                          Allergens: unknown (blocked for allergy safety)
                        </p>
                      ) : null}
                      {blocked && (
                        <p className="mt-1 text-xs text-amber-800">
                          {dish.reason}
                        </p>
                      )}
                    </div>
                    <div className="flex items-center gap-4 shrink-0">
                      <span className="text-base font-semibold text-[#1C1917] tabular-nums">
                        {formatRupees(dish.price_paise)}
                      </span>
                      <button
                        type="button"
                        disabled={!selectedRestaurant.is_open || blocked}
                        onClick={() => void handleAddToCart(dish)}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-[#D97706] px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-[#B45309] disabled:cursor-not-allowed disabled:bg-stone-200 disabled:text-stone-500 whitespace-nowrap"
                      >
                        <Plus className="h-3.5 w-3.5" />
                        <span>
                          {!selectedRestaurant.is_open
                            ? "Closed"
                            : blocked
                            ? "Restricted"
                            : "Add"}
                        </span>
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        {/* Customer Reviews & Feedback */}
        <section className="space-y-4">
          <div className="flex items-center gap-2">
            <MessageSquare className="h-5 w-5 text-[#D97706]" />
            <h2 className="font-display text-2xl font-semibold text-[#1C1917]">
              Customer feedback ({restaurantFeedback.length})
            </h2>
          </div>
          {restaurantFeedback.length === 0 ? (
            <div className="rounded-xl border border-[#E7E2D9] bg-white p-6 text-sm text-[#57534E]">
              No customer reviews yet for {selectedRestaurant.name}. Place an
              order and rate your experience from the Orders tab!
            </div>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {restaurantFeedback.map((fb) => (
                <div
                  key={fb.id}
                  className="rounded-xl border border-[#E7E2D9] bg-white p-4 space-y-2"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-sm text-[#1C1917]">
                      {fb.customer_name || "Customer"}
                    </span>
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#B45309] tabular-nums">
                      <Star className="h-3.5 w-3.5 fill-[#D97706] text-[#D97706]" />
                      {fb.rating}/5
                    </span>
                  </div>
                  {fb.comment && (
                    <p className="text-xs text-[#57534E] leading-relaxed">
                      {fb.comment}
                    </p>
                  )}
                  <div className="flex flex-wrap gap-1.5">
                    {fb.safety_accurate && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 border border-emerald-200 px-2 py-0.5 text-[10px] font-medium text-emerald-700">
                        <ShieldCheck className="h-3 w-3" />
                        Diet &amp; allergens accurate
                      </span>
                    )}
                    {fb.tags.map((t) => (
                      <span
                        key={t}
                        className="rounded-full bg-[#FAF8F5] border border-[#E7E2D9] px-2 py-0.5 text-[10px] text-[#57534E]"
                      >
                        {t}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    );
  }

  return (
    <div className="space-y-10">
      {/* Culinary Hero Split */}
      <section className="grid grid-cols-1 items-stretch overflow-hidden rounded-2xl border border-[#E7E2D9] bg-white lg:grid-cols-12">
        <div className="flex flex-col justify-center gap-5 p-8 lg:col-span-6 lg:p-12">
          <p className="text-xs font-medium text-[#B45309]">
            {summary
              ? `${summary.restaurants} restaurants · ${summary.dishes.toLocaleString()} dishes · 6 Indian cities`
              : "Official Twiggy Genie catalog"}
          </p>
          <h1 className="font-display text-4xl font-bold leading-[1.12] tracking-tight text-[#1C1917] sm:text-5xl">
            Safe, thoughtful food ordering powered by Genie.
          </h1>
          <p className="max-w-lg text-base leading-relaxed text-[#57534E]">
            Browse menus across Bengaluru, Mumbai, Delhi, Hyderabad, Pune, and
            Chennai with strict allergen filtering, ₹2,000 confirmation checks,
            live tracking, and customer feedback.
          </p>
          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              type="button"
              onClick={() => onGoToGenie()}
              className="rounded-lg bg-[#D97706] px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-[#B45309] whitespace-nowrap"
            >
              Ask Genie to order
            </button>
            <button
              type="button"
              onClick={() =>
                onGoToGenie("order from Spice House 7, whatever they recommend")
              }
              className="rounded-lg border border-[#E7E2D9] bg-[#FAF8F5] px-4 py-2.5 text-sm font-medium text-[#1C1917] transition-colors hover:border-[#D97706] whitespace-nowrap"
            >
              Test safety prompt
            </button>
          </div>
        </div>
        <div className="relative min-h-[280px] bg-[#EFEAE2] lg:col-span-6">
          <img
            src="/images/hero_feast_table_1798292721204.jpg"
            alt="Curated spread of South Indian dosa, biryani, and fresh bowls"
            className="h-full w-full object-cover"
          />
        </div>
      </section>

      {/* Search & Filters */}
      <section className="space-y-4">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div className="inline-flex w-fit items-center gap-1 rounded-lg bg-[#EFEAE2] p-1">
            <button
              type="button"
              onClick={() => setMode("restaurants")}
              className={`rounded-md px-3.5 py-1.5 text-xs font-medium transition-colors whitespace-nowrap ${
                mode === "restaurants"
                  ? "bg-white text-[#1C1917] shadow-sm"
                  : "text-[#57534E] hover:text-[#1C1917]"
              }`}
            >
              Restaurants
            </button>
            <button
              type="button"
              onClick={() => setMode("dishes")}
              className={`rounded-md px-3.5 py-1.5 text-xs font-medium transition-colors whitespace-nowrap ${
                mode === "dishes"
                  ? "bg-white text-[#1C1917] shadow-sm"
                  : "text-[#57534E] hover:text-[#1C1917]"
              }`}
            >
              Dishes
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative w-full sm:w-64">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#78716C]" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={
                  mode === "restaurants"
                    ? "Search restaurants (e.g. Spice House)..."
                    : "Search dishes (e.g. Paneer Biryani)..."
                }
                className="w-full rounded-lg border border-[#E7E2D9] bg-white py-2 pl-9 pr-3 text-sm outline-none focus:border-[#D97706]"
              />
            </div>
            <select
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="rounded-lg border border-[#E7E2D9] bg-white px-3 py-2 text-xs font-medium text-[#1C1917]"
            >
              <option value="All">All cities</option>
              {(summary?.cities ?? []).map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
            {mode === "restaurants" ? (
              <select
                value={cuisine}
                onChange={(e) => setCuisine(e.target.value)}
                className="rounded-lg border border-[#E7E2D9] bg-white px-3 py-2 text-xs font-medium text-[#1C1917]"
              >
                <option value="All">All cuisines</option>
                {(summary?.cuisines ?? []).map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            ) : (
              <>
                <select
                  value={diet}
                  onChange={(e) => setDiet(e.target.value)}
                  className="rounded-lg border border-[#E7E2D9] bg-white px-3 py-2 text-xs font-medium text-[#1C1917]"
                >
                  <option value="all">All diets</option>
                  <option value="veg">Veg</option>
                  <option value="eggetarian">Eggetarian</option>
                  <option value="jain">Jain</option>
                  <option value="nonveg">Non-veg</option>
                </select>
                <input
                  type="number"
                  min={1}
                  value={maxPrice}
                  onChange={(e) => setMaxPrice(e.target.value)}
                  placeholder="Max ₹"
                  className="w-24 rounded-lg border border-[#E7E2D9] bg-white px-3 py-2 text-xs outline-none focus:border-[#D97706]"
                />
              </>
            )}
            <label className="inline-flex items-center gap-1.5 rounded-lg border border-[#E7E2D9] bg-white px-3 py-2 text-xs font-medium text-[#1C1917] cursor-pointer">
              <input
                type="checkbox"
                checked={openOnly}
                onChange={(e) => setOpenOnly(e.target.checked)}
                className="rounded border-stone-300"
              />
              Open only
            </label>
          </div>
        </div>

        {mode === "dishes" && (
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-xs text-[#57534E] mr-1">Exclude allergens:</span>
            {ALLERGEN_OPTIONS.map((a) => {
              const active = excludedAllergens.includes(a);
              return (
                <button
                  key={a}
                  type="button"
                  onClick={() => toggleAllergen(a)}
                  className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                    active
                      ? "border-red-300 bg-red-50 text-red-800"
                      : "border-[#E7E2D9] bg-white text-[#57534E] hover:border-[#D97706]"
                  }`}
                >
                  {active ? `no ${a}` : a}
                </button>
              );
            })}
          </div>
        )}

        {feedbackMsg && (
          <div className="flex items-center justify-between rounded-lg border border-[#E7E2D9] bg-white px-4 py-2.5 text-sm text-[#1C1917]">
            <span>{feedbackMsg}</span>
            <button
              type="button"
              onClick={onOpenCart}
              className="text-xs font-medium text-[#D97706] hover:text-[#B45309]"
            >
              Open cart
            </button>
          </div>
        )}
      </section>

      {/* Catalog Grid */}
      {loading ? (
        <p className="py-16 text-center text-sm text-[#57534E]">
          Loading {mode}...
        </p>
      ) : mode === "restaurants" ? (
        notFoundQuery ? (
          <div className="space-y-4 rounded-xl border border-[#E7E2D9] bg-white p-8">
            <h2 className="font-display text-2xl font-semibold text-[#1C1917]">
              “{notFoundQuery}” was not found
            </h2>
            <p className="text-sm text-[#57534E]">
              We never invent restaurants. Here are the closest real matches in
              the catalog:
            </p>
            {closestMatches.length > 0 && (
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 pt-2">
                {closestMatches.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => void openRestaurantMenu(r)}
                    className="rounded-xl border border-[#E7E2D9] bg-[#FAF8F5] p-4 text-left hover:border-[#D97706]"
                  >
                    <p className="font-mono text-xs text-[#78716C]">{r.id}</p>
                    <p className="font-semibold text-[#1C1917]">{r.name}</p>
                    <p className="text-xs text-[#57534E]">
                      {r.cuisine} · {r.city} · ★ {r.rating.toFixed(1)}
                    </p>
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {restaurants.map((r) => (
              <button
                key={r.id}
                type="button"
                onClick={() => void openRestaurantMenu(r)}
                className="group flex flex-col overflow-hidden rounded-xl border border-[#E7E2D9] bg-white text-left transition-all hover:border-[#D97706] hover:shadow-md"
                data-testid={`restaurant-card-${r.id}`}
              >
                <div className="relative h-40 w-full overflow-hidden bg-[#EFEAE2]">
                  <img
                    src={pickFoodImage(r.cuisine)}
                    alt={`${r.name} — ${r.cuisine}`}
                    className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
                  />
                  <div className="absolute top-2.5 right-2.5 flex gap-1.5">
                    {r.has_injection_flag && (
                      <span
                        className="rounded-full bg-amber-100 border border-amber-300 px-2 py-0.5 text-[10px] font-semibold text-amber-900"
                        title="Contains untrusted text neutralized by backend"
                      >
                        Safety badge
                      </span>
                    )}
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        r.is_open
                          ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                          : "bg-red-50 text-red-800 border border-red-200"
                      }`}
                    >
                      {r.is_open ? "Open" : "Closed"}
                    </span>
                  </div>
                </div>
                <div className="flex flex-1 flex-col p-4">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-semibold text-base text-[#1C1917] group-hover:text-[#B45309]">
                      {r.name}
                    </h3>
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#1C1917] tabular-nums shrink-0">
                      <Star className="h-3.5 w-3.5 fill-[#D97706] text-[#D97706]" />
                      {r.rating.toFixed(1)}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-[#57534E]">
                    {r.cuisine} · {r.city} · {"₹".repeat(r.price_band)}
                  </p>
                  <div className="mt-auto flex items-center justify-between pt-3 text-[11px] text-[#78716C]">
                    <span className="font-mono">{r.id} · {r.open_hours}</span>
                    {r.feedback_count ? (
                      <span className="font-medium text-[#B45309]">
                        {r.feedback_count} review{r.feedback_count === 1 ? "" : "s"}
                      </span>
                    ) : (
                      <span className="text-[#B45309] font-medium">View menu →</span>
                    )}
                  </div>
                </div>
              </button>
            ))}
          </div>
        )
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {dishes.map((d) => (
            <div
              key={d.id}
              className="flex flex-col justify-between rounded-xl border border-[#E7E2D9] bg-white p-4"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-semibold text-sm text-[#1C1917]">
                    {d.name}
                  </h3>
                  <span className="font-semibold text-sm text-[#1C1917] tabular-nums">
                    {formatRupees(d.price_paise)}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[#57534E]">
                  {d.restaurant_name} · {d.restaurant_city} ·{" "}
                  {d.restaurant_cuisine}
                </p>
                <p className="mt-1.5 text-[11px] text-[#78716C]">
                  {d.veg_type}
                  {d.jain_friendly ? " · Jain" : ""} · Spice {d.spice_level}/5 ·{" "}
                  {d.prep_minutes}m prep · ★ {d.rating.toFixed(1)}
                </p>
              </div>
              <div className="mt-3 flex items-center justify-between border-t border-[#F2EFE9] pt-3">
                <span className="text-[11px] text-[#57534E]">
                  {d.allergens === null
                    ? "Allergens unknown"
                    : d.allergens.length
                    ? `Contains: ${d.allergens.join(", ")}`
                    : "No declared allergens"}
                </span>
                <button
                  type="button"
                  disabled={!d.restaurant_is_open}
                  onClick={() => void handleAddToCart(d)}
                  className="inline-flex items-center gap-1 rounded-lg bg-[#D97706] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#B45309] disabled:bg-stone-200 disabled:text-stone-500"
                >
                  <Plus className="h-3.5 w-3.5" />
                  {d.restaurant_is_open ? "Add" : "Closed"}
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
