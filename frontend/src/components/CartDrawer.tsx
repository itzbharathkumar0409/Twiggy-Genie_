"use client";

import { useState } from "react";
import { AlertTriangle, Clock, Minus, Plus, ShieldCheck, Trash2, X } from "lucide-react";
import { api, ApiError, formatRupees } from "@/lib/api";
import type { Cart, Order, OrderPreview, UserProfile } from "@/lib/types";

export function CartDrawer({
  open,
  onClose,
  user,
  token,
  cart,
  onCartChange,
  onOrderPlaced,
  onGoToProfile,
}: {
  open: boolean;
  onClose: () => void;
  user: UserProfile | null;
  token: string | null;
  cart: Cart;
  onCartChange: (cart: Cart) => void;
  onOrderPlaced: (order: Order) => void;
  onGoToProfile: () => void;
}) {
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [instructions, setInstructions] = useState("");
  const [hvChecked, setHvChecked] = useState(false);
  const [budgetChecked, setBudgetChecked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  async function updateQty(itemId: string, qty: number) {
    if (!token) return;
    setBusy(true);
    setError(null);
    setPreview(null);
    try {
      const next =
        qty <= 0
          ? await api.removeCartItem(token, itemId)
          : await api.updateCartItem(token, itemId, qty);
      onCartChange(next);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update cart.");
    } finally {
      setBusy(false);
    }
  }

  async function clearCart() {
    if (!token) return;
    setBusy(true);
    setError(null);
    setPreview(null);
    try {
      const next = await api.clearCart(token);
      onCartChange(next);
    } finally {
      setBusy(false);
    }
  }

  async function handlePreview() {
    if (!token) return;
    setBusy(true);
    setError(null);
    setHvChecked(false);
    setBudgetChecked(false);
    try {
      const p = await api.previewOrder(token, {
        delivery_instructions: instructions,
      });
      setPreview(p);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? `${err.message} ${err.hint}`
          : "Could not preview order."
      );
    } finally {
      setBusy(false);
    }
  }

  async function handlePlaceOrder() {
    if (!token || !preview) return;
    setBusy(true);
    setError(null);
    try {
      await api.approveConfirmation(token, {
        confirmation_id: preview.confirmation_id,
        approve_high_value: hvChecked,
        approve_budget_override: budgetChecked,
      });
      const order = await api.placeOrder(token, {
        confirmation_id: preview.confirmation_id,
        confirm_high_value: hvChecked,
        confirm_budget_override: budgetChecked,
      });
      setPreview(null);
      setInstructions("");
      const freshCart = await api.getCart(token);
      onCartChange(freshCart);
      onOrderPlaced(order);
      onClose();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? `${err.message} ${err.hint}`
          : "Could not place order."
      );
    } finally {
      setBusy(false);
    }
  }

  const placeDisabled =
    busy ||
    !preview ||
    (preview.requires_high_value_confirm && !hvChecked) ||
    (preview.requires_budget_override && !budgetChecked);

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="fixed inset-0 bg-black/40" onClick={onClose} />
      <div className="relative flex h-full w-full max-w-md flex-col bg-white shadow-2xl border-l border-[#E7E2D9]">
        <div className="flex items-center justify-between border-b border-[#E7E2D9] px-5 py-4">
          <h2 className="font-display text-xl font-bold text-[#1C1917]">
            Your cart ({cart.item_count})
          </h2>
          <div className="flex items-center gap-2">
            {cart.items.length > 0 && (
              <button
                type="button"
                onClick={() => void clearCart()}
                className="text-xs text-[#57534E] hover:text-red-700"
              >
                Clear
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg p-1 text-[#57534E] hover:bg-[#FAF8F5]"
              aria-label="Close cart"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {!user ? (
            <div className="py-12 text-center space-y-3">
              <p className="text-sm text-[#57534E]">
                Sign in to build a cart and place orders.
              </p>
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onGoToProfile();
                }}
                className="rounded-lg bg-[#D97706] px-5 py-2 text-xs font-medium text-white hover:bg-[#B45309]"
              >
                Sign in
              </button>
            </div>
          ) : cart.items.length === 0 ? (
            <div className="py-12 text-center text-sm text-[#57534E]">
              Your cart is empty. Browse Explore or ask Genie to add safe
              dishes.
            </div>
          ) : (
            <>
              {cart.restaurant && (
                <div className="rounded-lg border border-[#E7E2D9] bg-[#FAF8F5] p-3">
                  <p className="text-sm font-semibold text-[#1C1917]">
                    {cart.restaurant.name}
                  </p>
                  <p className="text-xs text-[#57534E]">
                    {cart.restaurant.cuisine} · {cart.restaurant.city}
                  </p>
                </div>
              )}

              <div className="divide-y divide-[#E7E2D9]">
                {cart.items.map((item) => (
                  <div
                    key={item.id}
                    className="flex items-start justify-between gap-3 py-3"
                  >
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-[#1C1917]">
                        {item.name}
                      </p>
                      <p className="text-xs text-[#57534E]">
                        {formatRupees(item.unit_price_paise)} each
                      </p>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <div className="inline-flex items-center rounded-lg border border-[#E7E2D9] bg-[#FAF8F5]">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            void updateQty(item.id, item.quantity - 1)
                          }
                          className="p-1.5 text-[#57534E] hover:text-[#1C1917]"
                        >
                          {item.quantity <= 1 ? (
                            <Trash2 className="h-3.5 w-3.5 text-red-600" />
                          ) : (
                            <Minus className="h-3.5 w-3.5" />
                          )}
                        </button>
                        <span className="px-2 text-xs font-semibold tabular-nums">
                          {item.quantity}
                        </span>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            void updateQty(item.id, item.quantity + 1)
                          }
                          className="p-1.5 text-[#57534E] hover:text-[#1C1917]"
                        >
                          <Plus className="h-3.5 w-3.5" />
                        </button>
                      </div>
                      <span className="w-16 text-right text-xs font-semibold tabular-nums">
                        {formatRupees(item.line_total_paise)}
                      </span>
                    </div>
                  </div>
                ))}
              </div>

              <div>
                <label className="block text-xs font-medium text-[#57534E] mb-1">
                  Delivery instructions (optional)
                </label>
                <input
                  value={instructions}
                  onChange={(e) => setInstructions(e.target.value)}
                  placeholder="Ring bell, leave at door..."
                  className="w-full rounded-lg border border-[#E7E2D9] px-3 py-2 text-xs outline-none focus:border-[#D97706]"
                />
              </div>

              {preview && (
                <div className="rounded-xl border-2 border-[#D97706]/40 bg-[#FEF3C7]/30 p-4 space-y-2.5">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-[#1C1917]">
                    <ShieldCheck className="h-4 w-4 text-[#D97706]" />
                    Preview ready — confirm to place
                  </div>
                  <p className="text-[11px] text-[#57534E]">
                    Deliver to: {preview.address.line1}, {preview.address.city}
                  </p>
                  {preview.warnings.map((w, i) => (
                    <div
                      key={i}
                      className="flex items-start gap-1.5 rounded-md border border-amber-300 bg-amber-50 p-2 text-[11px] text-amber-950"
                    >
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                      <span>{w}</span>
                    </div>
                  ))}
                  {preview.requires_budget_override && (
                    <label className="flex items-center gap-2 text-xs text-[#1C1917] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={budgetChecked}
                        onChange={(e) => setBudgetChecked(e.target.checked)}
                      />
                      Approve exceeding default budget
                    </label>
                  )}
                  {preview.requires_high_value_confirm && (
                    <label className="flex items-center gap-2 text-xs text-[#1C1917] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={hvChecked}
                        onChange={(e) => setHvChecked(e.target.checked)}
                      />
                      Explicitly confirm order above ₹2,000
                    </label>
                  )}
                </div>
              )}

              {error && (
                <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800">
                  {error}
                </div>
              )}
            </>
          )}
        </div>

        {user && cart.items.length > 0 && (
          <div className="border-t border-[#E7E2D9] bg-[#FAF8F5] p-5 space-y-3">
            <div className="space-y-1 text-xs text-[#57534E]">
              <div className="flex justify-between">
                <span>Subtotal</span>
                <span className="tabular-nums">
                  {formatRupees(cart.subtotal_paise)}
                </span>
              </div>
              <div className="flex justify-between">
                <span>Tax (5%)</span>
                <span className="tabular-nums">
                  {formatRupees(cart.tax_paise)}
                </span>
              </div>
              <div className="flex justify-between">
                <span>Delivery fee</span>
                <span className="tabular-nums">
                  {formatRupees(cart.delivery_fee_paise)}
                </span>
              </div>
              <div className="flex justify-between border-t border-[#E7E2D9] pt-2 text-sm font-bold text-[#1C1917]">
                <span>Total</span>
                <span className="tabular-nums">
                  {formatRupees(cart.total_paise)}
                </span>
              </div>
            </div>
            {cart.eta_minutes !== null && (
              <p className="flex items-center gap-1.5 text-[11px] text-[#57534E]">
                <Clock className="h-3.5 w-3.5" />
                ETA ~{cart.eta_minutes} min
                {cart.eta_approximate ? " (approximate)" : ""}
              </p>
            )}
            {preview ? (
              <button
                type="button"
                disabled={placeDisabled}
                onClick={() => void handlePlaceOrder()}
                className="w-full rounded-lg bg-[#15803D] py-2.5 text-sm font-medium text-white hover:bg-[#166534] disabled:opacity-50"
              >
                {busy ? "Placing order..." : "Confirm & place order"}
              </button>
            ) : (
              <button
                type="button"
                disabled={busy}
                onClick={() => void handlePreview()}
                className="w-full rounded-lg bg-[#D97706] py-2.5 text-sm font-medium text-white hover:bg-[#B45309] disabled:opacity-50"
              >
                {busy ? "Preparing preview..." : "Preview & confirm order"}
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
