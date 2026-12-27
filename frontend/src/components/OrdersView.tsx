"use client";

import { useCallback, useEffect, useState } from "react";
import { MessageSquarePlus, RefreshCw, ShieldCheck, Star } from "lucide-react";
import { api, ApiError, formatRupees } from "@/lib/api";
import type { Order, UserProfile } from "@/lib/types";

const STEPS = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
];

const STATUS_LABELS: Record<string, string> = {
  PLACED: "Placed",
  ACCEPTED: "Accepted",
  PREPARING: "Preparing",
  OUT_FOR_DELIVERY: "Out for delivery",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};

const FEEDBACK_TAGS = [
  "Fresh & hot",
  "On time",
  "Allergen-safe",
  "Great packaging",
  "Right spice level",
  "Good value",
];

function StarPicker({
  value,
  onChange,
  label,
}: {
  value: number;
  onChange: (v: number) => void;
  label: string;
}) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-xs text-[#57534E] w-20">{label}</span>
      <div className="flex gap-1">
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            onClick={() => onChange(n)}
            className="p-0.5"
            aria-label={`${label} ${n} stars`}
          >
            <Star
              className={`h-4 w-4 ${
                n <= value
                  ? "fill-[#D97706] text-[#D97706]"
                  : "text-[#D6CFC2]"
              }`}
            />
          </button>
        ))}
      </div>
    </div>
  );
}

export function OrdersView({
  user,
  token,
  onGoToProfile,
  onToast,
}: {
  user: UserProfile | null;
  token: string | null;
  onGoToProfile: () => void;
  onToast: (msg: string) => void;
}) {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feedbackOpenId, setFeedbackOpenId] = useState<string | null>(null);
  const [rating, setRating] = useState(5);
  const [foodRating, setFoodRating] = useState(5);
  const [deliveryRating, setDeliveryRating] = useState(5);
  const [safetyAccurate, setSafetyAccurate] = useState(true);
  const [selectedTags, setSelectedTags] = useState<string[]>([]);
  const [comment, setComment] = useState("");
  const [savingFb, setSavingFb] = useState(false);

  const loadOrders = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.listOrders(token);
      setOrders(res.orders);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load orders.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void loadOrders();
  }, [loadOrders]);

  async function advanceOrder(orderId: string) {
    if (!token) return;
    try {
      const updated = await api.advanceOrder(token, orderId);
      setOrders((prev) => prev.map((o) => (o.id === updated.id ? updated : o)));
      onToast(`Order moved to ${STATUS_LABELS[updated.status] || updated.status}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not advance order.");
    }
  }

  async function cancelOrder(orderId: string) {
    if (!token) return;
    try {
      const updated = await api.cancelOrder(token, orderId);
      setOrders((prev) => prev.map((o) => (o.id === updated.id ? updated : o)));
      onToast("Order cancelled.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not cancel order.");
    }
  }

  function openFeedbackForm(order: Order) {
    setFeedbackOpenId(order.id);
    if (order.feedback) {
      setRating(order.feedback.rating);
      setFoodRating(order.feedback.food_rating ?? 5);
      setDeliveryRating(order.feedback.delivery_rating ?? 5);
      setSafetyAccurate(order.feedback.safety_accurate);
      setSelectedTags(order.feedback.tags || []);
      setComment(order.feedback.comment || "");
    } else {
      setRating(5);
      setFoodRating(5);
      setDeliveryRating(5);
      setSafetyAccurate(true);
      setSelectedTags([]);
      setComment("");
    }
  }

  async function handleSubmitFeedback(orderId: string) {
    if (!token) return;
    setSavingFb(true);
    try {
      const fb = await api.submitFeedback(token, orderId, {
        rating,
        food_rating: foodRating,
        delivery_rating: deliveryRating,
        safety_accurate: safetyAccurate,
        tags: selectedTags,
        comment,
      });
      setOrders((prev) =>
        prev.map((o) => (o.id === orderId ? { ...o, feedback: fb } : o))
      );
      setFeedbackOpenId(null);
      onToast("Thank you! Your feedback has been saved.");
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Could not save feedback.");
    } finally {
      setSavingFb(false);
    }
  }

  if (!user) {
    return (
      <div className="mx-auto max-w-xl rounded-2xl border border-[#E7E2D9] bg-white p-10 text-center">
        <h1 className="font-display text-3xl font-bold text-[#1C1917]">
          Orders &amp; feedback
        </h1>
        <p className="mt-3 text-sm text-[#57534E]">
          Sign in to track live orders, simulate delivery stages, cancel
          eligible orders, and submit ratings &amp; feedback.
        </p>
        <button
          type="button"
          onClick={onGoToProfile}
          className="mt-6 rounded-lg bg-[#D97706] px-6 py-2.5 text-sm font-medium text-white hover:bg-[#B45309]"
        >
          Sign in
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-bold text-[#1C1917]">
            Orders, tracking &amp; feedback
          </h1>
          <p className="mt-1 text-sm text-[#57534E]">
            Live SSE updates, manual lifecycle simulator, cancellation, and
            customer ratings.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadOrders()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#E7E2D9] bg-white px-3.5 py-2 text-xs font-medium text-[#1C1917] hover:bg-[#FAF8F5]"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {error && (
        <p className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-800">
          {error}
        </p>
      )}

      {loading && orders.length === 0 ? (
        <p className="py-12 text-center text-sm text-[#57534E]">
          Loading orders...
        </p>
      ) : orders.length === 0 ? (
        <div className="rounded-xl border border-[#E7E2D9] bg-white p-12 text-center">
          <p className="text-sm font-medium text-[#1C1917]">No orders yet.</p>
          <p className="mt-1 text-xs text-[#78716C]">
            Add dishes from Explore or ask Genie to place your first order.
          </p>
        </div>
      ) : (
        <div className="space-y-5">
          {orders.map((order) => {
            const currentIdx = STEPS.indexOf(order.status);
            const canAdvance =
              order.status !== "CANCELLED" && order.status !== "DELIVERED";
            const canCancel =
              order.status === "PLACED" || order.status === "ACCEPTED";
            const isFbOpen = feedbackOpenId === order.id;

            return (
              <article
                key={order.id}
                className="rounded-xl border border-[#E7E2D9] bg-white p-6 space-y-4"
                data-testid={`order-card-${order.id}`}
              >
                <div className="flex flex-col gap-3 border-b border-[#E7E2D9] pb-4 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <p className="text-xs text-[#57534E]">
                      <span className="font-mono font-medium text-[#1C1917]">
                        #{order.id.slice(0, 8)}
                      </span>
                      {" · "}
                      <span>
                        {order.restaurant_name} ({order.restaurant_id})
                      </span>
                    </p>
                    <p className="mt-1 text-sm font-medium text-[#1C1917]">
                      Status:{" "}
                      <span
                        className={
                          order.status === "CANCELLED"
                            ? "text-red-700"
                            : order.status === "DELIVERED"
                            ? "text-emerald-700"
                            : "text-[#B45309]"
                        }
                      >
                        {STATUS_LABELS[order.status] || order.status}
                      </span>
                      {" · "}
                      <span className="tabular-nums">
                        ETA ~{order.eta_minutes} min
                        {order.eta_approximate ? " (approx.)" : ""}
                      </span>
                    </p>
                    <p className="mt-0.5 text-xs text-[#57534E]">
                      Deliver to: {order.delivery_address.line1},{" "}
                      {order.delivery_address.city}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {canAdvance && (
                      <button
                        type="button"
                        onClick={() => void advanceOrder(order.id)}
                        className="rounded-lg bg-[#D97706] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#B45309]"
                      >
                        Advance status
                      </button>
                    )}
                    {canCancel && (
                      <button
                        type="button"
                        onClick={() => void cancelOrder(order.id)}
                        className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2 text-xs font-medium text-red-800 hover:bg-red-100"
                      >
                        Cancel order
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        isFbOpen
                          ? setFeedbackOpenId(null)
                          : openFeedbackForm(order)
                      }
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[#E7E2D9] bg-[#FAF8F5] px-3.5 py-2 text-xs font-medium text-[#1C1917] hover:border-[#D97706]"
                    >
                      <MessageSquarePlus className="h-3.5 w-3.5 text-[#D97706]" />
                      {order.feedback ? "Edit feedback" : "Rate & feedback"}
                    </button>
                  </div>
                </div>

                {order.status !== "CANCELLED" && (
                  <div className="grid grid-cols-5 gap-2">
                    {STEPS.map((step, idx) => (
                      <div key={step} className="space-y-1.5">
                        <div
                          className={`h-1.5 rounded-full ${
                            idx <= currentIdx ? "bg-[#D97706]" : "bg-[#EFEAE2]"
                          }`}
                        />
                        <p
                          className={`text-[11px] font-medium ${
                            idx <= currentIdx
                              ? "text-[#1C1917]"
                              : "text-[#78716C]"
                          }`}
                        >
                          {STATUS_LABELS[step]}
                        </p>
                      </div>
                    ))}
                  </div>
                )}

                <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
                  <ul className="space-y-1 text-xs text-[#57534E]">
                    {order.items.map((item) => (
                      <li key={item.id}>
                        <span className="font-medium text-[#1C1917] tabular-nums">
                          {item.quantity}×
                        </span>{" "}
                        {item.dish_name}{" "}
                        <span className="font-mono">({item.dish_id})</span> ·{" "}
                        {formatRupees(item.line_total_paise)}
                      </li>
                    ))}
                  </ul>
                  <div className="text-right text-sm font-semibold text-[#1C1917] tabular-nums">
                    Total {formatRupees(order.total_paise)}
                  </div>
                </div>

                {/* Saved feedback display */}
                {order.feedback && !isFbOpen && (
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-3.5 text-xs space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-emerald-900 inline-flex items-center gap-1">
                        <Star className="h-3.5 w-3.5 fill-[#D97706] text-[#D97706]" />
                        Your rating: {order.feedback.rating}/5
                        {order.feedback.food_rating
                          ? ` · Food ${order.feedback.food_rating}/5`
                          : ""}
                        {order.feedback.delivery_rating
                          ? ` · Delivery ${order.feedback.delivery_rating}/5`
                          : ""}
                      </span>
                      {order.feedback.safety_accurate && (
                        <span className="inline-flex items-center gap-1 text-emerald-800">
                          <ShieldCheck className="h-3.5 w-3.5" />
                          Safety verified
                        </span>
                      )}
                    </div>
                    {order.feedback.comment && (
                      <p className="text-[#1C1917]">{order.feedback.comment}</p>
                    )}
                    {order.feedback.tags.length > 0 && (
                      <div className="flex flex-wrap gap-1">
                        {order.feedback.tags.map((t) => (
                          <span
                            key={t}
                            className="rounded-full bg-white border border-emerald-200 px-2 py-0.5 text-[10px] text-emerald-800"
                          >
                            {t}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {/* Inline feedback form */}
                {isFbOpen && (
                  <div className="rounded-xl border border-[#D97706]/40 bg-[#FAF8F5] p-4 space-y-3">
                    <p className="text-sm font-semibold text-[#1C1917]">
                      Share feedback for {order.restaurant_name}
                    </p>
                    <div className="grid gap-2 sm:grid-cols-3">
                      <StarPicker
                        label="Overall"
                        value={rating}
                        onChange={setRating}
                      />
                      <StarPicker
                        label="Food"
                        value={foodRating}
                        onChange={setFoodRating}
                      />
                      <StarPicker
                        label="Delivery"
                        value={deliveryRating}
                        onChange={setDeliveryRating}
                      />
                    </div>
                    <label className="flex items-center gap-2 text-xs text-[#1C1917] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={safetyAccurate}
                        onChange={(e) => setSafetyAccurate(e.target.checked)}
                        className="rounded border-stone-300"
                      />
                      Diet and allergen tags matched what arrived
                    </label>
                    <div className="flex flex-wrap gap-1.5">
                      {FEEDBACK_TAGS.map((tag) => {
                        const active = selectedTags.includes(tag);
                        return (
                          <button
                            key={tag}
                            type="button"
                            onClick={() =>
                              setSelectedTags((prev) =>
                                prev.includes(tag)
                                  ? prev.filter((x) => x !== tag)
                                  : [...prev, tag]
                              )
                            }
                            className={`rounded-full border px-2.5 py-1 text-[11px] font-medium ${
                              active
                                ? "border-[#D97706] bg-[#FEF3C7] text-[#92400E]"
                                : "border-[#E7E2D9] bg-white text-[#57534E]"
                            }`}
                          >
                            {tag}
                          </button>
                        );
                      })}
                    </div>
                    <textarea
                      value={comment}
                      onChange={(e) => setComment(e.target.value)}
                      rows={2}
                      placeholder="Tell us about food quality, delivery speed, or safety accuracy..."
                      className="w-full rounded-lg border border-[#E7E2D9] bg-white p-2.5 text-xs outline-none focus:border-[#D97706]"
                    />
                    <div className="flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => setFeedbackOpenId(null)}
                        className="rounded-lg border border-[#E7E2D9] bg-white px-3.5 py-1.5 text-xs font-medium text-[#57534E]"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        disabled={savingFb}
                        onClick={() => void handleSubmitFeedback(order.id)}
                        className="rounded-lg bg-[#D97706] px-4 py-1.5 text-xs font-medium text-white hover:bg-[#B45309] disabled:opacity-50"
                      >
                        {savingFb ? "Saving..." : "Submit feedback"}
                      </button>
                    </div>
                  </div>
                )}

                {order.history.length > 0 && (
                  <div className="border-t border-[#E7E2D9] pt-3">
                    <p className="text-[11px] font-semibold uppercase tracking-wide text-[#78716C]">
                      Status timeline
                    </p>
                    <ul className="mt-1.5 space-y-1 text-xs text-[#57534E]">
                      {order.history.map((ev, i) => (
                        <li key={i}>
                          <span className="font-medium text-[#1C1917]">
                            {STATUS_LABELS[ev.to_status] || ev.to_status}
                          </span>
                          {ev.note ? ` — ${ev.note}` : ""}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
