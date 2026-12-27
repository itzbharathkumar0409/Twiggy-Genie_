import * as React from "react";
import { cn } from "@/lib/utils";

type BadgeVariant = "default" | "veg" | "egg" | "nonveg" | "jain" | "warn" | "danger" | "info";

const variantClasses: Record<BadgeVariant, string> = {
  default: "bg-stone-100 text-stone-700 border-stone-200",
  veg: "bg-emerald-50 text-emerald-800 border-emerald-200",
  egg: "bg-amber-50 text-amber-800 border-amber-200",
  nonveg: "bg-rose-50 text-rose-800 border-rose-200",
  jain: "bg-teal-50 text-teal-800 border-teal-200",
  warn: "bg-orange-50 text-orange-800 border-orange-200",
  danger: "bg-red-50 text-red-800 border-red-200",
  info: "bg-sky-50 text-sky-800 border-sky-200",
};

export function Badge({
  children,
  variant = "default",
  className,
}: {
  children: React.ReactNode;
  variant?: BadgeVariant;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium",
        variantClasses[variant],
        className
      )}
    >
      {children}
    </span>
  );
}
