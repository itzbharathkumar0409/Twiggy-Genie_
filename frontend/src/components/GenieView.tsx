"use client";

import { useEffect, useRef, useState } from "react";
import { Send, Sparkles } from "lucide-react";
import { api, ApiError, streamChatSSE } from "@/lib/api";
import {
  ConfirmationCard,
  RestaurantDishCards,
  ToolTraceList,
} from "@/components/ChatCards";
import type {
  Cart,
  ChatCard,
  ChatMessage,
  ConversationSummary,
  Order,
  OrderPreview,
  ToolTrace,
  UserProfile,
} from "@/lib/types";

const SUGGESTED_PROMPTS = [
  "Order something spicy under 450 without peanuts",
  "Chinese food, I am allergic to soy",
  "Order from Spice House 7, whatever they recommend",
  "Order 10 paneer biryanis for the office",
  "Something nice",
];

function renderFormattedText(text: string) {
  return text.split("\n").map((line, i) => {
    const parts = line.split(/(\*\*[^*]+\*\*)/g);
    return (
      <p key={i} className={i > 0 ? "mt-1.5" : ""}>
        {parts.map((part, j) =>
          part.startsWith("**") && part.endsWith("**") ? (
            <strong key={j} className="font-semibold text-[#1C1917]">
              {part.slice(2, -2)}
            </strong>
          ) : (
            <span key={j}>{part}</span>
          )
        )}
      </p>
    );
  });
}

export function GenieView({
  user,
  token,
  initialPrompt,
  onConsumePrompt,
  onCartChange,
  onOrderPlaced,
  onGoToProfile,
  onToast,
}: {
  user: UserProfile | null;
  token: string | null;
  initialPrompt?: string;
  onConsumePrompt: () => void;
  onCartChange: (cart: Cart) => void;
  onOrderPlaced: (order: Order) => void;
  onGoToProfile: () => void;
  onToast: (msg: string) => void;
}) {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [busyDishId, setBusyDishId] = useState<string | null>(null);
  const [placingConfId, setPlacingConfId] = useState<string | null>(null);
  const [placedOrdersMap, setPlacedOrdersMap] = useState<Record<string, string>>({});
  const chatEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (token) {
      api
        .listConversations(token)
        .then((r) => setConversations(r.conversations))
        .catch(() => {});
    }
  }, [token]);

  useEffect(() => {
    if (initialPrompt && token && !sending) {
      onConsumePrompt();
      void sendMessage(initialPrompt);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialPrompt, token]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  async function loadConversation(id: string) {
    if (!token) return;
    try {
      const detail = await api.getConversation(token, id);
      setActiveConvId(detail.id);
      setMessages(
        detail.messages.map((m) => ({
          id: m.id,
          role: m.role,
          content: m.content,
          mode: m.metadata?.mode,
          cards: (m.metadata?.cards as ChatCard[] | undefined) || [],
          confirmation: m.metadata?.confirmation || null,
        }))
      );
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Could not load chat.");
    }
  }

  async function sendMessage(textToSend?: string) {
    const content = (textToSend ?? input).trim();
    if (!content || !token || sending) return;
    setInput("");
    setSending(true);

    const userMsgId = `u-${Date.now()}`;
    const assistantMsgId = `a-${Date.now() + 1}`;
    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content },
      { id: assistantMsgId, role: "assistant", content: "", traces: [], cards: [] },
    ]);

    try {
      await streamChatSSE(
        token,
        { message: content, conversation_id: activeConvId },
        {
          onEvent: (event, data) => {
            if (event === "tool_start") {
              const trace: ToolTrace = {
                id: `${data.tool}-${Date.now()}-${Math.random()}`,
                tool: String(data.tool),
                label: String(data.label),
                status: "running",
              };
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId
                    ? { ...m, traces: [...(m.traces || []), trace] }
                    : m
                )
              );
            } else if (event === "tool_result") {
              setMessages((prev) =>
                prev.map((m) => {
                  if (m.id !== assistantMsgId) return m;
                  const traces = [...(m.traces || [])];
                  for (let i = traces.length - 1; i >= 0; i--) {
                    if (
                      traces[i].tool === data.tool &&
                      traces[i].status === "running"
                    ) {
                      traces[i] = {
                        ...traces[i],
                        status: data.ok ? "succeeded" : "failed",
                        summary: String(data.summary || traces[i].label),
                      };
                      break;
                    }
                  }
                  return { ...m, traces };
                })
              );
            } else if (event === "cart_updated") {
              onCartChange(data as unknown as Cart);
            } else if (event === "confirmation_required") {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId
                    ? { ...m, confirmation: data as unknown as OrderPreview }
                    : m
                )
              );
            } else if (event === "token") {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId
                    ? { ...m, content: m.content + String(data.text || "") }
                    : m
                )
              );
            } else if (event === "done") {
              if (data.conversation_id) {
                setActiveConvId(String(data.conversation_id));
              }
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId
                    ? {
                        ...m,
                        mode: String(data.mode || ""),
                        cards: (data.cards as ChatCard[] | undefined) || m.cards,
                        confirmation:
                          (data.confirmation as OrderPreview | undefined) ||
                          m.confirmation,
                      }
                    : m
                )
              );
              api
                .listConversations(token)
                .then((r) => setConversations(r.conversations));
              api.getCart(token).then(onCartChange);
            }
          },
          onError: (err) => onToast(err.message),
        }
      );
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Failed to reach backend.");
    } finally {
      setSending(false);
    }
  }

  async function handleAddDish(dishId: string) {
    if (!token) return;
    setBusyDishId(dishId);
    try {
      const current = await api.getCart(token);
      const existing = current.items.find((i) => i.dish_id === dishId);
      const fresh = await api.setCartItem(
        token,
        dishId,
        existing ? existing.quantity + 1 : 1
      );
      onCartChange(fresh);
      onToast("Added to cart.");
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Could not add dish.");
    } finally {
      setBusyDishId(null);
    }
  }

  async function handleConfirmOrder(
    confirmationId: string,
    opts: { confirmHighValue: boolean; confirmBudgetOverride: boolean }
  ) {
    if (!token) return;
    setPlacingConfId(confirmationId);
    try {
      await api.approveConfirmation(token, {
        confirmation_id: confirmationId,
        approve_high_value: opts.confirmHighValue,
        approve_budget_override: opts.confirmBudgetOverride,
      });
      const order = await api.placeOrder(token, {
        confirmation_id: confirmationId,
        confirm_high_value: opts.confirmHighValue,
        confirm_budget_override: opts.confirmBudgetOverride,
      });
      setPlacedOrdersMap((prev) => ({ ...prev, [confirmationId]: order.id }));
      const freshCart = await api.getCart(token);
      onCartChange(freshCart);
      onOrderPlaced(order);
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Order failed.");
    } finally {
      setPlacingConfId(null);
    }
  }

  if (!user || !token) {
    return (
      <div className="mx-auto max-w-xl rounded-2xl border border-[#E7E2D9] bg-white p-10 text-center">
        <Sparkles className="mx-auto h-9 w-9 text-[#D97706] mb-3" />
        <h1 className="font-display text-3xl font-bold text-[#1C1917]">
          Meet Genie, your safety-first food assistant
        </h1>
        <p className="mt-3 text-sm text-[#57534E]">
          Sign in or launch an instant isolated profile to chat with Genie,
          build carts, preview bills, and place confirmed orders.
        </p>
        <button
          type="button"
          onClick={onGoToProfile}
          className="mt-6 rounded-lg bg-[#D97706] px-6 py-2.5 text-sm font-medium text-white hover:bg-[#B45309]"
        >
          Sign in / Start instant profile
        </button>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* Recent chats column */}
      <aside className="lg:col-span-3 space-y-3">
        <button
          type="button"
          onClick={() => {
            setActiveConvId(null);
            setMessages([]);
          }}
          className="w-full rounded-lg bg-[#1C1917] px-4 py-2.5 text-xs font-medium text-white hover:bg-[#292524]"
        >
          + New Genie chat
        </button>
        <div className="rounded-xl border border-[#E7E2D9] bg-white p-3 space-y-1">
          <p className="px-2 py-1 text-[11px] font-semibold uppercase tracking-wide text-[#78716C]">
            Recent chats
          </p>
          {conversations.length === 0 ? (
            <p className="px-2 py-2 text-xs text-[#78716C]">No chats yet.</p>
          ) : (
            conversations.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => void loadConversation(c.id)}
                className={`w-full rounded-lg px-2.5 py-2 text-left text-xs truncate transition-colors ${
                  activeConvId === c.id
                    ? "bg-[#FEF3C7] text-[#92400E] font-medium"
                    : "text-[#57534E] hover:bg-[#FAF8F5]"
                }`}
              >
                {c.title}
              </button>
            ))
          )}
        </div>
        <div className="rounded-xl border border-[#E7E2D9] bg-white p-3.5 text-xs text-[#57534E] space-y-1">
          <p className="font-semibold text-[#1C1917]">Active safety rules</p>
          <p>
            City: <strong className="text-[#1C1917]">{user.city}</strong>
          </p>
          <p>
            Diet: <strong className="text-[#1C1917]">{user.diet}</strong>
          </p>
          <p>
            Blocked:{" "}
            <strong className="text-[#1C1917]">
              {user.allergens.length ? user.allergens.join(", ") : "none"}
            </strong>
          </p>
          {user.default_budget !== null && (
            <p>
              Budget:{" "}
              <strong className="text-[#1C1917]">₹{user.default_budget}</strong>
            </p>
          )}
        </div>
      </aside>

      {/* Main chat column */}
      <div className="lg:col-span-9 flex flex-col rounded-2xl border border-[#E7E2D9] bg-white overflow-hidden min-h-[580px]">
        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          {messages.length === 0 ? (
            <div className="py-10 text-center">
              <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#FEF3C7] text-[#D97706]">
                <Sparkles className="h-6 w-6" />
              </div>
              <h1 className="font-display text-3xl font-bold text-[#1C1917]">
                What can Genie order safely for you?
              </h1>
              <p className="mx-auto mt-2 max-w-md text-sm text-[#57534E]">
                Every recommendation obeys your profile diet and allergens.
                Nothing is ordered until you approve.
              </p>
              <div className="mx-auto mt-6 grid max-w-2xl gap-2.5 sm:grid-cols-2">
                {SUGGESTED_PROMPTS.map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => void sendMessage(p)}
                    className="rounded-xl border border-[#E7E2D9] bg-[#FAF8F5] px-4 py-3 text-left text-xs font-medium text-[#1C1917] hover:border-[#D97706] hover:bg-[#FEF3C7]/40 transition-colors"
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex ${
                  msg.role === "user" ? "justify-end" : "justify-start"
                }`}
              >
                <div
                  className={
                    msg.role === "user"
                      ? "max-w-[85%] rounded-2xl rounded-br-sm bg-[#1C1917] px-4 py-2.5 text-sm text-white"
                      : "w-full"
                  }
                >
                  {msg.role === "assistant" && msg.traces && (
                    <ToolTraceList traces={msg.traces} />
                  )}
                  {msg.role === "user" ? (
                    msg.content
                  ) : (
                    <div className="rounded-2xl rounded-bl-sm border border-[#E7E2D9] bg-[#FAF8F5] px-4 py-3 text-sm text-[#1C1917]">
                      {msg.content ? (
                        renderFormattedText(msg.content)
                      ) : (
                        <span className="text-xs text-[#78716C]">
                          Thinking...
                        </span>
                      )}
                      {msg.mode === "deterministic_fallback" && (
                        <p className="mt-2 border-t border-[#E7E2D9] pt-2 text-[10px] text-[#78716C]">
                          Deterministic safety agent mode (set GEMINI_API_KEY
                          for live Gemini tool calling)
                        </p>
                      )}
                    </div>
                  )}
                  {msg.cards && msg.cards.length > 0 && (
                    <RestaurantDishCards
                      cards={msg.cards}
                      onAddDish={handleAddDish}
                      busyDishId={busyDishId}
                    />
                  )}
                  {msg.confirmation && (
                    <ConfirmationCard
                      preview={msg.confirmation}
                      onConfirm={(opts) =>
                        handleConfirmOrder(
                          msg.confirmation!.confirmation_id,
                          opts
                        )
                      }
                      placing={
                        placingConfId === msg.confirmation.confirmation_id
                      }
                      placedOrderId={
                        placedOrdersMap[msg.confirmation.confirmation_id]
                      }
                    />
                  )}
                </div>
              </div>
            ))
          )}
          <div ref={chatEndRef} />
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void sendMessage();
          }}
          className="flex items-center gap-2 border-t border-[#E7E2D9] bg-[#FAF8F5] p-3"
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask Genie for safe meals, swaps, budgets, or say yes to confirm..."
            className="flex-1 rounded-lg border border-[#E7E2D9] bg-white px-4 py-2.5 text-sm outline-none focus:border-[#D97706]"
            disabled={sending}
            data-testid="chat-input"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#D97706] px-5 py-2.5 text-sm font-medium text-white hover:bg-[#B45309] disabled:opacity-50"
            data-testid="send-btn"
          >
            <Send className="h-4 w-4" />
            Send
          </button>
        </form>
      </div>
    </div>
  );
}
