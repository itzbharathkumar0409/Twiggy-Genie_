import type {
  Cart,
  ConversationSummary,
  DatasetSummary,
  Dish,
  EvalReport,
  Order,
  OrderFeedback,
  OrderPreview,
  RestaurantCardData,
  UserProfile,
} from "./types";

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  code: string;
  hint: string;
  status: number;

  constructor(code: string, message: string, hint: string, status: number) {
    super(message);
    this.code = code;
    this.hint = hint;
    this.status = status;
  }
}

export function formatRupees(paise: number): string {
  const rupees = paise / 100;
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: paise % 100 === 0 ? 0 : 2,
  }).format(rupees);
}

async function request<T>(
  path: string,
  token: string | null,
  init: RequestInit = {}
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_URL}${path}`, { ...init, headers });
  const text = await res.text();
  const data = text ? JSON.parse(text) : {};
  if (!res.ok) {
    throw new ApiError(
      data.code || "HTTP_ERROR",
      data.message || `Request failed (${res.status})`,
      data.hint || "",
      res.status
    );
  }
  return data as T;
}

export const api = {
  datasetSummary: () => request<DatasetSummary>("/api/dataset/summary", null),

  publicRestaurants: (params: URLSearchParams) =>
    request<{
      total: number;
      restaurants: RestaurantCardData[];
      not_found_query?: string | null;
      closest_matches?: RestaurantCardData[];
    }>(`/api/public/restaurants?${params.toString()}`, null),

  publicRestaurantMenu: (id: string, params?: URLSearchParams) =>
    request<{
      restaurant: RestaurantCardData;
      dishes: Dish[];
      feedback: OrderFeedback[];
    }>(
      `/api/public/restaurants/${encodeURIComponent(id)}/menu${
        params && params.toString() ? `?${params.toString()}` : ""
      }`,
      null
    ),

  publicDishes: (params: URLSearchParams) =>
    request<{ dishes: Dish[]; total: number }>(
      `/api/public/dishes?${params.toString()}`,
      null
    ),

  evalReport: () => request<EvalReport>("/api/eval/report", null),

  signup: (payload: {
    name: string;
    email: string;
    password: string;
    city: string;
    diet: string;
    allergens: string[];
    default_budget?: number | null;
    address_line1?: string;
  }) =>
    request<{ token: string; user: UserProfile }>("/api/auth/signup", null, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  login: (email: string, password: string) =>
    request<{ token: string; user: UserProfile }>("/api/auth/login", null, {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  logout: (token: string) =>
    request<{ message: string }>("/api/auth/logout", token, {
      method: "POST",
    }),

  evalToken: (payload: {
    diet: string;
    allergens: string[];
    city: string;
    budget?: number;
  }) =>
    request<{ token: string }>("/api/eval/token", null, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getProfile: (token: string) => request<UserProfile>("/api/profile", token),

  updateProfile: (token: string, payload: Record<string, unknown>) =>
    request<UserProfile>("/api/profile", token, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  getCart: (token: string) => request<Cart>("/api/cart", token),

  clearCart: (token: string) =>
    request<Cart>("/api/cart", token, { method: "DELETE" }),

  setCartItem: (token: string, dish_id: string, quantity: number) =>
    request<Cart>("/api/cart/items", token, {
      method: "POST",
      body: JSON.stringify({ dish_id, quantity }),
    }),

  updateCartItem: (token: string, item_id: string, quantity: number) =>
    request<Cart>(`/api/cart/items/${item_id}`, token, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    }),

  removeCartItem: (token: string, item_id: string) =>
    request<Cart>(`/api/cart/items/${item_id}`, token, { method: "DELETE" }),

  previewOrder: (
    token: string,
    payload: { delivery_instructions?: string; conversation_id?: string | null } = {}
  ) =>
    request<OrderPreview>("/api/orders/preview", token, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  approveConfirmation: (
    token: string,
    payload: {
      confirmation_id: string;
      approve_high_value?: boolean;
      approve_budget_override?: boolean;
    }
  ) =>
    request<{ approved: boolean }>("/api/orders/confirm-approval", token, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  placeOrder: (
    token: string,
    payload: {
      confirmation_id: string;
      confirm_high_value?: boolean;
      confirm_budget_override?: boolean;
    }
  ) =>
    request<Order>("/api/orders", token, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listOrders: (token: string) =>
    request<{ orders: Order[] }>("/api/orders", token),

  advanceOrder: (token: string, orderId: string) =>
    request<Order>(`/api/orders/${encodeURIComponent(orderId)}/advance`, token, {
      method: "POST",
    }),

  cancelOrder: (token: string, orderId: string, reason = "Cancelled by customer") =>
    request<Order>(`/api/orders/${encodeURIComponent(orderId)}/cancel`, token, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  submitFeedback: (
    token: string,
    orderId: string,
    payload: {
      rating: number;
      food_rating?: number | null;
      delivery_rating?: number | null;
      safety_accurate: boolean;
      tags: string[];
      comment: string;
    }
  ) =>
    request<OrderFeedback>(
      `/api/orders/${encodeURIComponent(orderId)}/feedback`,
      token,
      { method: "POST", body: JSON.stringify(payload) }
    ),

  myFeedback: (token: string) =>
    request<{ feedback: OrderFeedback[] }>("/api/orders/feedback/mine", token),

  listConversations: (token: string) =>
    request<{ conversations: ConversationSummary[] }>(
      "/api/chat/conversations",
      token
    ),

  getConversation: (token: string, id: string) =>
    request<{
      id: string;
      title: string;
      messages: Array<{
        id: string;
        role: "user" | "assistant";
        content: string;
        metadata?: {
          mode?: string;
          cards?: unknown[];
          confirmation?: OrderPreview | null;
        };
      }>;
    }>(`/api/chat/conversations/${id}`, token),
};

export interface SSEHandlers {
  onEvent: (event: string, data: Record<string, unknown>) => void;
  onError: (err: Error) => void;
}

export async function streamChatSSE(
  token: string,
  payload: { message: string; conversation_id?: string | null },
  handlers: SSEHandlers,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_URL}/api/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      Accept: "text/event-stream",
    },
    body: JSON.stringify(payload),
    signal,
  });

  if (!res.ok || !res.body) {
    const msg = await res.text();
    throw new Error(msg || `Stream failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const chunks = buffer.split(/\r?\n\r?\n/);
    buffer = chunks.pop() || "";

    for (const chunk of chunks) {
      let eventName = "message";
      const dataLines: string[] = [];
      for (const line of chunk.split(/\r?\n/)) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (dataLines.length === 0) continue;
      try {
        const parsed = JSON.parse(dataLines.join("\n"));
        handlers.onEvent(eventName, parsed);
      } catch {
        // Ignore SSE heartbeats
      }
    }
  }
}
