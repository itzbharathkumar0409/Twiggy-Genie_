"use client";

import { useState } from "react";
import { ShieldCheck, Sparkles, UtensilsCrossed } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import type { UserProfile } from "@/lib/types";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS = ["veg", "eggetarian", "jain", "nonveg"];
const ALLERGENS = ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut", "fish"];

export function AuthGate({
  onAuthenticated,
}: {
  onAuthenticated: (token: string, profile: UserProfile) => void;
}) {
  const [mode, setMode] = useState<"login" | "signup">("signup");
  const [name, setName] = useState("Asha");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [diet, setDiet] = useState("veg");
  const [selectedAllergens, setSelectedAllergens] = useState<string[]>(["peanut"]);
  const [budget, setBudget] = useState("500");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const toggleAllergen = (a: string) => {
    setSelectedAllergens((prev) =>
      prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]
    );
  };

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (mode === "login") {
        const res = await api.login(email, password);
        onAuthenticated(res.token, res.user);
      } else {
        const res = await api.signup({
          name: name.trim() || "Guest",
          email,
          password,
          city,
          diet,
          allergens: selectedAllergens,
          default_budget: budget ? Number(budget) : null,
          address_line1: `${city} City Center`,
        });
        onAuthenticated(res.token, res.user);
      }
    } catch (err) {
      setError(err instanceof ApiError ? `${err.message} ${err.hint}` : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleQuickEval() {
    setError(null);
    setLoading(true);
    try {
      const { token } = await api.evalToken({
        diet,
        allergens: selectedAllergens,
        city,
        budget: budget ? Number(budget) : undefined,
      });
      const profile = await api.getProfile(token);
      onAuthenticated(token, profile);
    } catch (err) {
      setError(err instanceof ApiError ? `${err.message}` : "Could not start demo session.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#faf9f7] p-4">
      <div className="w-full max-w-4xl grid md:grid-cols-2 rounded-2xl bg-white shadow-xl border border-stone-200 overflow-hidden">
        <div className="bg-gradient-to-br from-brand-600 via-orange-600 to-amber-600 p-8 text-white flex flex-col justify-between">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full bg-white/20 px-3 py-1 text-xs font-semibold mb-6">
              <Sparkles className="w-3.5 h-3.5" />
              Twiggy Genie
            </div>
            <h1 className="text-3xl font-bold leading-tight mb-3">
              Safe, smart food ordering powered by deterministic rules.
            </h1>
            <p className="text-orange-50 text-sm leading-relaxed">
              The LLM suggests — the Python backend decides. Every diet rule, allergen check,
              budget cap, and order confirmation is strictly enforced on the server.
            </p>
          </div>
          <div className="space-y-3 mt-8 text-xs text-orange-50">
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 shrink-0" />
              <span>120 restaurants, 3,000 real dishes across 6 cities</span>
            </div>
            <div className="flex items-center gap-2">
              <UtensilsCrossed className="w-4 h-4 shrink-0" />
              <span>Single-use cryptographic order confirmations &amp; live SSE tracking</span>
            </div>
          </div>
        </div>

        <div className="p-8">
          <div className="flex gap-2 mb-6 bg-stone-100 p-1 rounded-lg">
            <button
              type="button"
              onClick={() => { setMode("signup"); setError(null); }}
              className={`flex-1 py-1.5 rounded-md text-sm font-medium transition ${
                mode === "signup" ? "bg-white shadow text-stone-900" : "text-stone-600"
              }`}
            >
              Sign up
            </button>
            <button
              type="button"
              onClick={() => { setMode("login"); setError(null); }}
              className={`flex-1 py-1.5 rounded-md text-sm font-medium transition ${
                mode === "login" ? "bg-white shadow text-stone-900" : "text-stone-600"
              }`}
            >
              Log in
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-3.5">
            {mode === "signup" && (
              <div>
                <label className="block text-xs font-medium text-stone-600 mb-1">Name</label>
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full rounded-lg border border-stone-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500"
                  required
                />
              </div>
            )}

            <div>
              <label className="block text-xs font-medium text-stone-600 mb-1">Email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full rounded-lg border border-stone-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500"
                required
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-stone-600 mb-1">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Min 6 characters"
                minLength={6}
                className="w-full rounded-lg border border-stone-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500"
                required
              />
            </div>

            {mode === "signup" && (
              <>
                <div className="grid grid-cols-3 gap-2">
                  <div>
                    <label className="block text-xs font-medium text-stone-600 mb-1">City</label>
                    <select
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className="w-full rounded-lg border border-stone-200 px-2 py-2 text-xs bg-white"
                    >
                      {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-stone-600 mb-1">Diet</label>
                    <select
                      value={diet}
                      onChange={(e) => setDiet(e.target.value)}
                      className="w-full rounded-lg border border-stone-200 px-2 py-2 text-xs bg-white"
                    >
                      {DIETS.map((d) => <option key={d} value={d}>{d}</option>)}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-stone-600 mb-1">Budget (₹)</label>
                    <input
                      type="number"
                      value={budget}
                      onChange={(e) => setBudget(e.target.value)}
                      className="w-full rounded-lg border border-stone-200 px-2 py-2 text-xs"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-stone-600 mb-1.5">Allergens to block</label>
                  <div className="flex flex-wrap gap-1.5">
                    {ALLERGENS.map((a) => {
                      const active = selectedAllergens.includes(a);
                      return (
                        <button
                          key={a}
                          type="button"
                          onClick={() => toggleAllergen(a)}
                          className={`rounded-full px-2.5 py-1 text-[11px] border font-medium transition ${
                            active
                              ? "bg-red-50 border-red-300 text-red-700"
                              : "bg-stone-50 border-stone-200 text-stone-600 hover:bg-stone-100"
                          }`}
                        >
                          {a}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </>
            )}

            {error && (
              <div className="rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs p-2.5">
                {error}
              </div>
            )}

            <Button type="submit" className="w-full" size="lg" disabled={loading}>
              {loading ? "Please wait…" : mode === "login" ? "Log in" : "Create account"}
            </Button>
          </form>

          <div className="mt-4 pt-4 border-t border-stone-200">
            <Button
              type="button"
              variant="outline"
              className="w-full"
              onClick={handleQuickEval}
              disabled={loading}
              data-testid="quick-eval-btn"
            >
              <Sparkles className="w-4 h-4 text-brand-600" />
              Start instantly with isolated profile ({city}, {diet})
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
