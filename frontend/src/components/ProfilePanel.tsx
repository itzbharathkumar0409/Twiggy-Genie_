"use client";

import { useState } from "react";
import { Save, ShieldCheck } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import type { UserProfile } from "@/lib/types";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS = ["veg", "eggetarian", "jain", "nonveg"];
const ALLERGENS = ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut", "fish"];

export function ProfilePanel({
  token,
  profile,
  onUpdated,
}: {
  token: string;
  profile: UserProfile;
  onUpdated: (p: UserProfile) => void;
}) {
  const [name, setName] = useState(profile.name);
  const [city, setCity] = useState(profile.city);
  const [diet, setDiet] = useState(profile.diet);
  const [allergens, setAllergens] = useState<string[]>(profile.allergens);
  const [budget, setBudget] = useState(
    profile.default_budget !== null ? String(profile.default_budget) : ""
  );
  const [address, setAddress] = useState(profile.address?.line1 || "");
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) =>
      prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]
    );
  };

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    try {
      const updated = await api.updateProfile(token, {
        name,
        city,
        diet,
        allergens,
        default_budget: budget === "" ? null : Number(budget),
        address_line1: address,
      });
      onUpdated(updated);
      setMsg("Profile saved. Open order previews were refreshed for safety.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Failed to save profile.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form
      onSubmit={save}
      className="max-w-xl mx-auto bg-white rounded-xl border border-stone-200 p-6 shadow-sm space-y-4"
    >
      <div className="flex items-center gap-2 border-b border-stone-100 pb-3">
        <ShieldCheck className="w-5 h-5 text-brand-600" />
        <div>
          <h2 className="font-semibold text-stone-900">Safety Profile &amp; Address</h2>
          <p className="text-xs text-stone-500">
            Enforced server-side across every search, cart, MCP tool, and Genie chat.
          </p>
        </div>
      </div>

      <div className="grid sm:grid-cols-2 gap-3">
        <div>
          <label className="block text-xs font-medium text-stone-600 mb-1">Name</label>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="w-full rounded-lg border border-stone-200 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-stone-600 mb-1">City</label>
          <select
            value={city}
            onChange={(e) => setCity(e.target.value)}
            className="w-full rounded-lg border border-stone-200 px-3 py-2 text-sm bg-white"
          >
            {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-stone-600 mb-1">Diet</label>
          <select
            value={diet}
            onChange={(e) => setDiet(e.target.value)}
            className="w-full rounded-lg border border-stone-200 px-3 py-2 text-sm bg-white"
          >
            {DIETS.map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-stone-600 mb-1">
            Default budget (₹ total)
          </label>
          <input
            type="number"
            min="0"
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
            placeholder="Optional"
            className="w-full rounded-lg border border-stone-200 px-3 py-2 text-sm"
          />
        </div>
      </div>

      <div>
        <label className="block text-xs font-medium text-stone-600 mb-1">Delivery address</label>
        <input
          value={address}
          onChange={(e) => setAddress(e.target.value)}
          className="w-full rounded-lg border border-stone-200 px-3 py-2 text-sm"
        />
      </div>

      <div>
        <label className="block text-xs font-medium text-stone-600 mb-1.5">
          Allergens to strictly block
        </label>
        <div className="flex flex-wrap gap-1.5">
          {ALLERGENS.map((a) => {
            const active = allergens.includes(a);
            return (
              <button
                key={a}
                type="button"
                onClick={() => toggleAllergen(a)}
                className={`rounded-full px-3 py-1 text-xs border font-medium transition ${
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

      {msg && (
        <div className="rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs px-3 py-2">
          {msg}
        </div>
      )}

      <Button type="submit" disabled={saving}>
        <Save className="w-4 h-4" />
        {saving ? "Saving…" : "Save changes"}
      </Button>
    </form>
  );
}
