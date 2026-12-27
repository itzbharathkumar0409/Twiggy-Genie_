"use client";

import { Clock, Minus, Plus, ShoppingBag, Trash2, X } from "lucide-react";
import { formatRupees } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import type { Cart } from "@/lib/types";

export function CartPanel({
  cart,
  loading,
  onUpdateQty,
  onClear,
  onPreview,
  mobileOpen,
  onCloseMobile,
}: {
  cart: Cart | null;
  loading: boolean;
  onUpdateQty: (itemId: string, newQty: number) => void;
  onClear: () => void;
  onPreview: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}) {
  const content = (
    <div className="flex flex-col h-full bg-white border-l border-stone-200">
      <div className="px-4 py-3.5 border-b border-stone-200 flex items-center justify-between">
        <div className="flex items-center gap-2 font-semibold text-stone-900 text-sm">
          <ShoppingBag className="w-4 h-4 text-brand-600" />
          Live Cart
          {cart && cart.item_count > 0 && (
            <Badge variant="warn">{cart.item_count}</Badge>
          )}
        </div>
        <div className="flex items-center gap-1">
          {cart && cart.item_count > 0 && (
            <button
              onClick={onClear}
              className="text-xs text-stone-500 hover:text-red-600 px-2 py-1 rounded"
              title="Clear cart"
            >
              Clear
            </button>
          )}
          <button
            onClick={onCloseMobile}
            className="lg:hidden p-1 text-stone-500 hover:bg-stone-100 rounded"
            aria-label="Close cart"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-4">
        {!cart || cart.items.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center text-stone-400 px-4">
            <ShoppingBag className="w-10 h-10 mb-2 opacity-40" />
            <p className="text-sm font-medium text-stone-600">Your cart is empty</p>
            <p className="text-xs mt-1">
              Ask Genie for safe recommendations or click Add on any dish card.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {cart.restaurant && (
              <div className="rounded-lg bg-stone-50 border border-stone-200 p-2.5">
                <div className="font-semibold text-xs text-stone-900">
                  {cart.restaurant.name}
                </div>
                <div className="text-[11px] text-stone-500">
                  {cart.restaurant.cuisine} • {cart.restaurant.city}
                </div>
              </div>
            )}

            <div className="divide-y divide-stone-100">
              {cart.items.map((item) => (
                <div key={item.id} className="py-2.5 flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-xs font-medium text-stone-900 truncate">
                      {item.name}
                    </div>
                    <div className="text-[11px] text-stone-500 mt-0.5">
                      {formatRupees(item.unit_price_paise)} each
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <div className="inline-flex items-center rounded-lg border border-stone-200 bg-stone-50">
                      <button
                        onClick={() => onUpdateQty(item.id, item.quantity - 1)}
                        className="p-1 text-stone-600 hover:text-stone-900"
                        disabled={loading}
                        aria-label="Decrease quantity"
                      >
                        {item.quantity <= 1 ? (
                          <Trash2 className="w-3 h-3 text-red-500" />
                        ) : (
                          <Minus className="w-3 h-3" />
                        )}
                      </button>
                      <span className="px-2 text-xs font-semibold text-stone-900">
                        {item.quantity}
                      </span>
                      <button
                        onClick={() => onUpdateQty(item.id, item.quantity + 1)}
                        className="p-1 text-stone-600 hover:text-stone-900"
                        disabled={loading}
                        aria-label="Increase quantity"
                      >
                        <Plus className="w-3 h-3" />
                      </button>
                    </div>
                    <span className="text-xs font-semibold text-stone-900 w-14 text-right">
                      {formatRupees(item.line_total_paise)}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {cart && cart.items.length > 0 && (
        <div className="border-t border-stone-200 p-4 space-y-2.5 bg-stone-50/70">
          <div className="space-y-1 text-xs text-stone-600">
            <div className="flex justify-between">
              <span>Subtotal</span>
              <span>{formatRupees(cart.subtotal_paise)}</span>
            </div>
            <div className="flex justify-between">
              <span>Tax (5%)</span>
              <span>{formatRupees(cart.tax_paise)}</span>
            </div>
            <div className="flex justify-between">
              <span>Delivery fee</span>
              <span>{formatRupees(cart.delivery_fee_paise)}</span>
            </div>
            <div className="flex justify-between text-sm font-bold text-stone-900 pt-1.5 border-t border-stone-200">
              <span>Total</span>
              <span>{formatRupees(cart.total_paise)}</span>
            </div>
          </div>

          {cart.eta_minutes !== null && (
            <div className="flex items-center gap-1.5 text-[11px] text-stone-500">
              <Clock className="w-3.5 h-3.5" />
              <span>
                Est. delivery ~{cart.eta_minutes} min
                {cart.eta_approximate ? " (approximate)" : ""}
              </span>
            </div>
          )}

          {cart.exceeds_default_budget && cart.default_budget_paise && (
            <div className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-md px-2.5 py-1.5">
              Exceeds default budget ({formatRupees(cart.default_budget_paise)})
            </div>
          )}

          <Button
            className="w-full"
            size="lg"
            onClick={onPreview}
            disabled={loading}
            data-testid="preview-order-btn"
          >
            Preview &amp; confirm order
          </Button>
        </div>
      )}
    </div>
  );

  return (
    <>
      <aside className="hidden lg:block w-80 shrink-0 h-full">{content}</aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex justify-end">
          <div className="fixed inset-0 bg-black/40" onClick={onCloseMobile} />
          <div className="relative w-80 max-w-full h-full shadow-2xl">{content}</div>
        </div>
      )}
    </>
  );
}
