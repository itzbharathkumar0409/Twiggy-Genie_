"""Background order lifecycle simulator with SSE broadcast pub/sub."""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Any

from app import db as db_mod
from app.config import get_settings
from app.services.order_service import advance_due_orders

logger = logging.getLogger(__name__)


class OrderEventBus:
    """In-process pub/sub for live order status SSE streams, scoped per user_id."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def subscribe(self, user_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribers[user_id].add(queue)
        return queue

    def unsubscribe(self, user_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(user_id)
        if subs:
            subs.discard(queue)
            if not subs:
                self._subscribers.pop(user_id, None)

    def publish(self, user_id: str, event: dict[str, Any]) -> None:
        for queue in list(self._subscribers.get(user_id, ())):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass


order_event_bus = OrderEventBus()


async def run_order_simulator(stop_event: asyncio.Event) -> None:
    """Periodically advance active orders through the lifecycle and publish SSE events."""
    settings = get_settings()
    interval = max(2, settings.order_simulator_interval)
    poll_seconds = min(2.0, interval / 3.0)

    logger.info("Order lifecycle simulator started (stage interval=%ss)", interval)
    while not stop_event.is_set():
        try:
            with db_mod.SessionLocal() as db:
                transitions = advance_due_orders(db, interval_seconds=interval)
            for t in transitions:
                order_event_bus.publish(t["user_id"], t)
        except Exception:
            logger.exception("Error advancing orders in simulator")

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=poll_seconds)
        except TimeoutError:
            pass
    logger.info("Order lifecycle simulator stopped")
