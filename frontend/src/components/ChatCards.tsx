"use client";

import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Flame,
  Loader2,
  MapPin,
  Plus,
  ShieldCheck,
  Star,
  XCircle,
} from "lucide-react";
import { formatRupees } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { ChatCard, OrderPreview, ToolTrace } from "@/lib/types";

export function ToolTraceList({ traces }: { traces: ToolTrace[] }) {
  if (!traces.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5 mb-2">
      {traces.map((t) => (
        <div
          key={t.id}
          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium border ${
            t.status === "running"
              ? "bg-amber-50 border-amber-200 text-amber-800"
              : t.status === "succeeded"
              ? "bg-emerald-50 border-emerald-200 text-emerald-800"
              : "bg-red-50 border-red-200 text-red-700"
          }`}
        >
          {t.status === "running" && <Loader2 className="w-3 h-3 animate-spin" />}
          {t.status === "succeeded" && <CheckCircle2 className="w-3 h-3" />}
          {t.status === "failed" && <XCircle className="w-3 h-3" />}
          <span>{t.status === "running" ? t.label : t.summary || t.label}</span>
        </div>
      ))}
    </div>
  );
}

export function RestaurantDishCards({
  cards,
  onAddDish,
  busyDishId,
}: {
  cards: ChatCard[];
  onAddDish: (dishId: string) => void;
  busyDishId: string | null;
}) {
  if (!cards.length) return null;
  return (
    <div className="grid gap-3 mt-3 sm:grid-cols-2">
      {cards.map((card) => (
        <div
          key={card.restaurant.id}
          className="rounded-xl border border-stone-200 bg-white p-3.5 shadow-sm"
        >
          <div className="flex items-start justify-between gap-2 mb-2">
            <div>
              <h4 className="font-semibold text-sm text-stone-900">
                {card.restaurant.name}
              </h4>
              <div className="flex items-center gap-2 text-[11px] text-stone-500 mt-0.5">
                <span>{card.restaurant.cuisine}</span>
                <span>•</span>
                <span className="inline-flex items-center gap-0.5 text-amber-600 font-medium">
                  <Star className="w-3 h-3 fill-amber-400 text-amber-400" />
                  {card.restaurant.rating.toFixed(1)}
                </span>
                <span>•</span>
                <span className="inline-flex items-center gap-0.5">
                  <Clock className="w-3 h-3" />
                  ~{card.restaurant.eta_minutes}m
                  {card.restaurant.eta_approximate ? "*" : ""}
                </span>
              </div>
            </div>
            <Badge variant={card.restaurant.available ? "veg" : "danger"}>
              {card.restaurant.available ? "Open" : "Closed"}
            </Badge>
          </div>

          <div className="divide-y divide-stone-100">
            {card.dishes.map((dish) => (
              <div
                key={dish.id}
                className="py-2 flex items-center justify-between gap-2"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span className="text-xs font-medium text-stone-900 truncate">
                      {dish.name}
                    </span>
                    <Badge
                      variant={
                        dish.veg_type === "veg"
                          ? "veg"
                          : dish.veg_type === "egg"
                          ? "egg"
                          : "nonveg"
                      }
                    >
                      {dish.veg_type}
                    </Badge>
                    {dish.jain_friendly && <Badge variant="jain">Jain</Badge>}
                  </div>
                  <div className="flex items-center gap-2 text-[11px] text-stone-500 mt-0.5">
                    <span className="font-semibold text-stone-800">
                      {formatRupees(dish.price_paise)}
                    </span>
                    <span className="inline-flex items-center gap-0.5">
                      <Flame className="w-3 h-3 text-orange-500" />
                      {dish.spice_level}/5
                    </span>
                    <span>
                      {dish.allergens === null
                        ? "Allergens unknown"
                        : dish.allergens.length
                        ? `Contains: ${dish.allergens.join(", ")}`
                        : "No declared allergens"}
                    </span>
                  </div>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={!dish.allowed_for_you || busyDishId === dish.id}
                  onClick={() => onAddDish(dish.id)}
                  data-testid={`add-dish-${dish.id}`}
                >
                  <Plus className="w-3.5 h-3.5" />
                  Add
                </Button>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

export function ConfirmationCard({
  preview,
  onConfirm,
  placing,
  placedOrderId,
}: {
  preview: OrderPreview;
  onConfirm: (opts: {
    confirmHighValue: boolean;
    confirmBudgetOverride: boolean;
  }) => void;
  placing: boolean;
  placedOrderId?: string | null;
}) {
  const [hvChecked, setHvChecked] = useState(false);
  const [budgetChecked, setBudgetChecked] = useState(false);

  const needsHv = preview.requires_high_value_confirm;
  const needsBudget = preview.requires_budget_override;
  const disabled =
    placing ||
    Boolean(placedOrderId) ||
    (needsHv && !hvChecked) ||
    (needsBudget && !budgetChecked);

  return (
    <div
      className="mt-3 rounded-xl border-2 border-brand-200 bg-brand-50/40 p-4 shadow-sm"
      data-testid="confirmation-card"
    >
      <div className="flex items-center justify-between gap-2 mb-2">
        <div className="flex items-center gap-2 font-semibold text-sm text-stone-900">
          <ShieldCheck className="w-4 h-4 text-brand-600" />
          Review &amp; Confirm Order — {preview.cart.restaurant_name}
        </div>
        <span className="text-[11px] text-stone-500">
          ETA ~{preview.eta_minutes} min{preview.eta_approximate ? " (approx.)" : ""}
        </span>
      </div>

      <div className="text-xs text-stone-600 flex items-center gap-1.5 mb-2.5">
        <MapPin className="w-3.5 h-3.5 text-stone-400" />
        <span>
          {preview.address.line1}, {preview.address.city}
        </span>
      </div>

      <div className="rounded-lg bg-white border border-stone-200 p-3 text-xs space-y-1.5">
        {preview.cart.items.map((item) => (
          <div key={item.dish_id} className="flex justify-between">
            <span className="text-stone-700">
              {item.quantity}× {item.name}
            </span>
            <span className="font-medium text-stone-900">
              {formatRupees(item.line_total_paise)}
            </span>
          </div>
        ))}
        <div className="border-t border-stone-100 pt-1.5 mt-1.5 space-y-1 text-stone-600">
          <div className="flex justify-between">
            <span>Subtotal</span>
            <span>{formatRupees(preview.subtotal_paise)}</span>
          </div>
          <div className="flex justify-between">
            <span>Tax (5%)</span>
            <span>{formatRupees(preview.tax_paise)}</span>
          </div>
          <div className="flex justify-between">
            <span>Delivery fee</span>
            <span>{formatRupees(preview.delivery_fee_paise)}</span>
          </div>
          <div className="flex justify-between font-bold text-sm text-stone-900 pt-1 border-t border-stone-100">
            <span>Total</span>
            <span>{formatRupees(preview.total_paise)}</span>
          </div>
        </div>
      </div>

      {preview.warnings.length > 0 && (
        <div className="mt-2.5 space-y-1">
          {preview.warnings.map((w, i) => (
            <div
              key={i}
              className="flex items-start gap-1.5 text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-md px-2.5 py-1.5"
            >
              <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
              <span>{w}</span>
            </div>
          ))}
        </div>
      )}

      {!placedOrderId && (needsBudget || needsHv) && (
        <div className="mt-3 space-y-2 text-xs">
          {needsBudget && (
            <label className="flex items-center gap-2 cursor-pointer text-stone-800">
              <input
                type="checkbox"
                checked={budgetChecked}
                onChange={(e) => setBudgetChecked(e.target.checked)}
                className="rounded border-stone-300"
              />
              I approve exceeding my default budget for this order.
            </label>
          )}
          {needsHv && (
            <label className="flex items-center gap-2 cursor-pointer text-stone-800">
              <input
                type="checkbox"
                checked={hvChecked}
                onChange={(e) => setHvChecked(e.target.checked)}
                className="rounded border-stone-300"
              />
              I explicitly confirm this high-value order (above ₹2,000).
            </label>
          )}
        </div>
      )}

      <div className="mt-3 flex items-center justify-end gap-2">
        {placedOrderId ? (
          <Badge variant="veg" className="text-xs px-3 py-1">
            <CheckCircle2 className="w-3.5 h-3.5" />
            Order placed ({placedOrderId.slice(0, 8)}…)
          </Badge>
        ) : (
          <Button
            variant="success"
            disabled={disabled}
            onClick={() =>
              onConfirm({
                confirmHighValue: hvChecked,
                confirmBudgetOverride: budgetChecked,
              })
            }
            data-testid="place-order-btn"
          >
            {placing ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Placing order…
              </>
            ) : (
              "Place order"
            )}
          </Button>
        )}
      </div>
    </div>
  );
}
