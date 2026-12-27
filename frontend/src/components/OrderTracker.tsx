"use client";

import { CheckCircle2, Clock, Package, Truck, Utensils, XCircle } from "lucide-react";
import { formatRupees } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Order } from "@/lib/types";

const STAGES = [
  { key: "PLACED", label: "Placed", icon: Package },
  { key: "ACCEPTED", label: "Accepted", icon: CheckCircle2 },
  { key: "PREPARING", label: "Preparing", icon: Utensils },
  { key: "OUT_FOR_DELIVERY", label: "Out for delivery", icon: Truck },
  { key: "DELIVERED", label: "Delivered", icon: CheckCircle2 },
];

export function OrderTracker({
  orders,
  onCancel,
  cancellingId,
}: {
  orders: Order[];
  onCancel: (orderId: string) => void;
  cancellingId: string | null;
}) {
  if (!orders.length) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-center text-stone-500">
        <Package className="w-10 h-10 mb-2 opacity-40" />
        <p className="font-medium text-stone-700">No orders yet</p>
        <p className="text-xs mt-1">
          Orders you place through Genie or the cart will stream live status updates here.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4 max-w-3xl mx-auto">
      {orders.map((order) => {
        const isCancelled = order.status === "CANCELLED";
        const activeIdx = STAGES.findIndex((s) => s.key === order.status);
        const canCancel = order.status === "PLACED" || order.status === "ACCEPTED";

        return (
          <div
            key={order.id}
            className="rounded-xl border border-stone-200 bg-white p-5 shadow-sm"
            data-testid={`order-card-${order.id}`}
          >
            <div className="flex flex-wrap items-start justify-between gap-2 mb-4">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="font-semibold text-stone-900">
                    {order.restaurant_name}
                  </h3>
                  <Badge
                    variant={
                      isCancelled
                        ? "danger"
                        : order.status === "DELIVERED"
                        ? "veg"
                        : "info"
                    }
                  >
                    {order.status.replaceAll("_", " ")}
                  </Badge>
                </div>
                <p className="text-xs text-stone-500 mt-0.5">
                  Order #{order.id.slice(0, 8)} • {formatRupees(order.total_paise)} •{" "}
                  <span className="inline-flex items-center gap-1">
                    <Clock className="w-3 h-3" />
                    ETA ~{order.eta_minutes}m{order.eta_approximate ? " (approx.)" : ""}
                  </span>
                </p>
              </div>
              {canCancel && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => onCancel(order.id)}
                  disabled={cancellingId === order.id}
                >
                  <XCircle className="w-3.5 h-3.5 text-red-500" />
                  Cancel order
                </Button>
              )}
            </div>

            {!isCancelled ? (
              <div className="grid grid-cols-5 gap-2 mb-4">
                {STAGES.map((stage, idx) => {
                  const done = idx <= activeIdx;
                  const Icon = stage.icon;
                  return (
                    <div key={stage.key} className="flex flex-col items-center text-center">
                      <div
                        className={`w-8 h-8 rounded-full flex items-center justify-center border-2 transition ${
                          done
                            ? "bg-leaf-600 border-leaf-600 text-white"
                            : "bg-stone-50 border-stone-200 text-stone-400"
                        }`}
                      >
                        <Icon className="w-4 h-4" />
                      </div>
                      <span
                        className={`text-[10px] mt-1 font-medium ${
                          done ? "text-stone-900" : "text-stone-400"
                        }`}
                      >
                        {stage.label}
                      </span>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs px-3 py-2 mb-4">
                Cancelled: {order.cancelled_reason || "Cancelled by user"}
              </div>
            )}

            <div className="text-xs text-stone-600 space-y-1 border-t border-stone-100 pt-3">
              {order.items.map((item) => (
                <div key={item.id} className="flex justify-between">
                  <span>
                    {item.quantity}× {item.dish_name}
                  </span>
                  <span className="font-medium text-stone-800">
                    {formatRupees(item.line_total_paise)}
                  </span>
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
