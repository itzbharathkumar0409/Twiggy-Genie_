"use client";

import { useEffect, useState } from "react";
import { LogOut, Save, ShieldCheck, Sparkles, Star } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { DatasetSummary, OrderFeedback, UserProfile } from "@/lib/types";
import { ALLERGEN_OPTIONS, CITIES } from "@/lib/types";

const DIETS = ["veg", "eggetarian", "jain", "nonveg"];

export function ProfileView({
  summary,
  user,
  token,
  onAuth,
  onLogout,
  onUserUpdated,
}: {
  summary: DatasetSummary | null;
  user: UserProfile | null;
  token: string | null;
  onAuth: (token: string, profile: UserProfile) => void;
  onLogout: () => void;
  onUserUpdated: (p: UserProfile) => void;
}) {
  const [authMode, setAuthMode] = useState<"signup" | "login">("signup");
  const [name, setName] = useState("Asha");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [diet, setDiet] = useState("veg");
  const [allergens, setAllergens] = useState<string[]>(["peanut"]);
  const [budget, setBudget] = useState("500");
  const [address, setAddress] = useState("");
  const [loading, setLoading] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [myFeedback, setMyFeedback] = useState<OrderFeedback[]>([]);

  useEffect(() => {
    if (user && token) {
      setName(user.name);
      setCity(user.city);
      setDiet(user.diet);
      setAllergens(user.allergens);
      setBudget(user.default_budget !== null ? String(user.default_budget) : "");
      setAddress(user.address?.line1 || "");
      api
        .myFeedback(token)
        .then((r) => setMyFeedback(r.feedback))
        .catch(() => {});
    }
  }, [user, token]);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) =>
      prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]
    );
  };

  async function handleAuth(e: React.FormEvent) {
    e.preventDefault();
    setErrMsg(null);
    setLoading(true);
    try {
      if (authMode === "login") {
        const res = await api.login(email, password);
        onAuth(res.token, res.user);
      } else {
        const res = await api.signup({
          name: name.trim() || "Guest",
          email,
          password,
          city,
          diet,
          allergens,
          default_budget: budget ? Number(budget) : null,
          address_line1: address.trim() || `${city} City Center`,
        });
        onAuth(res.token, res.user);
      }
    } catch (err) {
      setErrMsg(
        err instanceof ApiError
          ? `${err.message} ${err.hint}`
          : "Authentication failed."
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleQuickEval() {
    setErrMsg(null);
    setLoading(true);
    try {
      const { token: tok } = await api.evalToken({
        diet,
        allergens,
        city,
        budget: budget ? Number(budget) : undefined,
      });
      const profile = await api.getProfile(tok);
      onAuth(tok, profile);
    } catch (err) {
      setErrMsg(
        err instanceof ApiError ? err.message : "Could not start demo profile."
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    setMsg(null);
    setErrMsg(null);
    setLoading(true);
    try {
      const updated = await api.updateProfile(token, {
        name,
        city,
        diet,
        allergens,
        default_budget: budget === "" ? null : Number(budget),
        address_line1: address,
      });
      onUserUpdated(updated);
      setMsg("Saved! Open order previews were refreshed for safety.");
    } catch (err) {
      setErrMsg(err instanceof ApiError ? err.message : "Could not save.");
    } finally {
      setLoading(false);
    }
  }

  if (!user || !token) {
    return (
      <div className="mx-auto max-w-lg rounded-2xl border border-[#E7E2D9] bg-white p-8 space-y-5">
        <div>
          <h1 className="font-display text-3xl font-bold text-[#1C1917]">
            {authMode === "signup" ? "Create your safety profile" : "Welcome back"}
          </h1>
          <p className="mt-1 text-sm text-[#57534E]">
            Your diet, allergens, and budget are strictly enforced on the
            server.
          </p>
        </div>

        <div className="flex gap-1 rounded-lg bg-[#EFEAE2] p-1">
          <button
            type="button"
            onClick={() => {
              setAuthMode("signup");
              setErrMsg(null);
            }}
            className={`flex-1 rounded-md py-1.5 text-xs font-medium ${
              authMode === "signup" ? "bg-white shadow text-[#1C1917]" : "text-[#57534E]"
            }`}
          >
            Sign up
          </button>
          <button
            type="button"
            onClick={() => {
              setAuthMode("login");
              setErrMsg(null);
            }}
            className={`flex-1 rounded-md py-1.5 text-xs font-medium ${
              authMode === "login" ? "bg-white shadow text-[#1C1917]" : "text-[#57534E]"
            }`}
          >
            Log in
          </button>
        </div>

        <form onSubmit={handleAuth} className="space-y-3">
          {authMode === "signup" && (
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Your name"
              className="w-full rounded-lg border border-[#E7E2D9] px-3 py-2 text-sm outline-none focus:border-[#D97706]"
              required
            />
          )}
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="Email address"
            className="w-full rounded-lg border border-[#E7E2D9] px-3 py-2 text-sm outline-none focus:border-[#D97706]"
            required
          />
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password (min 6 characters)"
            minLength={6}
            className="w-full rounded-lg border border-[#E7E2D9] px-3 py-2 text-sm outline-none focus:border-[#D97706]"
            required
          />

          {authMode === "signup" && (
            <>
              <div className="grid grid-cols-3 gap-2">
                <select
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="rounded-lg border border-[#E7E2D9] px-2 py-2 text-xs bg-white"
                >
                  {(summary?.cities ?? CITIES).map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
                <select
                  value={diet}
                  onChange={(e) => setDiet(e.target.value)}
                  className="rounded-lg border border-[#E7E2D9] px-2 py-2 text-xs bg-white"
                >
                  {DIETS.map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
                <input
                  type="number"
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  placeholder="Budget ₹"
                  className="rounded-lg border border-[#E7E2D9] px-2 py-2 text-xs"
                />
              </div>
              <div className="flex flex-wrap gap-1.5">
                {ALLERGEN_OPTIONS.map((a) => {
                  const active = allergens.includes(a);
                  return (
                    <button
                      key={a}
                      type="button"
                      onClick={() => toggleAllergen(a)}
                      className={`rounded-full border px-2.5 py-1 text-[11px] font-medium ${
                        active
                          ? "border-red-300 bg-red-50 text-red-800"
                          : "border-[#E7E2D9] bg-[#FAF8F5] text-[#57534E]"
                      }`}
                    >
                      {a}
                    </button>
                  );
                })}
              </div>
            </>
          )}

          {errMsg && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
              {errMsg}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-[#D97706] py-2.5 text-sm font-medium text-white hover:bg-[#B45309] disabled:opacity-50"
          >
            {loading
              ? "Please wait..."
              : authMode === "signup"
              ? "Create account"
              : "Log in"}
          </button>
        </form>

        <div className="border-t border-[#E7E2D9] pt-4">
          <button
            type="button"
            disabled={loading}
            onClick={() => void handleQuickEval()}
            className="w-full inline-flex items-center justify-center gap-2 rounded-lg border border-[#E7E2D9] bg-[#FAF8F5] py-2.5 text-xs font-medium text-[#1C1917] hover:border-[#D97706]"
            data-testid="quick-eval-btn"
          >
            <Sparkles className="h-4 w-4 text-[#D97706]" />
            Start instantly with isolated profile ({city}, {diet})
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <form
        onSubmit={handleSaveProfile}
        className="rounded-2xl border border-[#E7E2D9] bg-white p-6 space-y-4"
      >
        <div className="flex items-start justify-between border-b border-[#E7E2D9] pb-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-[#D97706]" />
            <div>
              <h1 className="font-display text-2xl font-bold text-[#1C1917]">
                {user.name}
              </h1>
              <p className="text-xs text-[#57534E]">{user.email}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onLogout}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#E7E2D9] px-3 py-1.5 text-xs font-medium text-[#57534E] hover:text-red-700"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </button>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-[#57534E] mb-1">
              Name
            </label>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-lg border border-[#E7E2D9] px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#57534E] mb-1">
              City
            </label>
            <select
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="w-full rounded-lg border border-[#E7E2D9] px-3 py-2 text-sm bg-white"
            >
              {(summary?.cities ?? CITIES).map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-[#57534E] mb-1">
              Diet restriction
            </label>
            <select
              value={diet}
              onChange={(e) => setDiet(e.target.value)}
              className="w-full rounded-lg border border-[#E7E2D9] px-3 py-2 text-sm bg-white"
            >
              {DIETS.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-[#57534E] mb-1">
              Default budget (₹ total)
            </label>
            <input
              type="number"
              min={0}
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              placeholder="Optional"
              className="w-full rounded-lg border border-[#E7E2D9] px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-[#57534E] mb-1">
            Delivery address
          </label>
          <input
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            className="w-full rounded-lg border border-[#E7E2D9] px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-[#57534E] mb-1.5">
            Blocked allergens
          </label>
          <div className="flex flex-wrap gap-1.5">
            {ALLERGEN_OPTIONS.map((a) => {
              const active = allergens.includes(a);
              return (
                <button
                  key={a}
                  type="button"
                  onClick={() => toggleAllergen(a)}
                  className={`rounded-full border px-3 py-1 text-xs font-medium ${
                    active
                      ? "border-red-300 bg-red-50 text-red-800"
                      : "border-[#E7E2D9] bg-[#FAF8F5] text-[#57534E]"
                  }`}
                >
                  {a}
                </button>
              );
            })}
          </div>
        </div>

        {msg && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
            {msg}
          </div>
        )}
        {errMsg && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
            {errMsg}
          </div>
        )}

        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg bg-[#D97706] px-5 py-2.5 text-sm font-medium text-white hover:bg-[#B45309] disabled:opacity-50"
        >
          <Save className="h-4 w-4" />
          {loading ? "Saving..." : "Save changes"}
        </button>
      </form>

      {/* Submitted Feedback History */}
      <div className="rounded-2xl border border-[#E7E2D9] bg-white p-6 space-y-3">
        <h2 className="font-display text-xl font-semibold text-[#1C1917]">
          Your submitted feedback ({myFeedback.length})
        </h2>
        {myFeedback.length === 0 ? (
          <p className="text-xs text-[#78716C]">
            After placing an order, submit a rating from the Orders tab to see
            it here.
          </p>
        ) : (
          <div className="space-y-3">
            {myFeedback.map((fb) => (
              <div
                key={fb.id}
                className="rounded-xl border border-[#E7E2D9] bg-[#FAF8F5] p-3.5 text-xs space-y-1"
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-[#1C1917]">
                    {fb.restaurant_name || fb.restaurant_id}
                  </span>
                  <span className="inline-flex items-center gap-1 font-semibold text-[#B45309]">
                    <Star className="h-3.5 w-3.5 fill-[#D97706] text-[#D97706]" />
                    {fb.rating}/5
                  </span>
                </div>
                {fb.comment && <p className="text-[#57534E]">{fb.comment}</p>}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
