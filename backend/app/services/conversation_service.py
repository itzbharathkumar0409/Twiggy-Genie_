"""Conversation persistence service scoped by authenticated user ID."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Conversation, ConversationMessage, User


def create_conversation(db: Session, user: User, title: str = "New chat") -> Conversation:
    conv = Conversation(
        user_id=user.id,
        title=title.strip()[:200] or "New chat",
        mentioned_allergens=[],
        strictest_diet=None,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def get_user_conversation(db: Session, user: User, conversation_id: str) -> Conversation:
    conv = db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user.id,
        )
    ).scalar_one_or_none()
    if conv is None:
        raise AppError(
            code="CONVERSATION_NOT_FOUND",
            message="Conversation not found.",
            hint="Start a new chat or choose one of your recent conversations.",
            status_code=404,
        )
    return conv


def list_conversations(db: Session, user: User) -> list[dict[str, Any]]:
    rows = db.execute(
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
    ).scalars().all()
    return [
        {
            "id": c.id,
            "title": c.title,
            "mentioned_allergens": list(c.mentioned_allergens or []),
            "strictest_diet": c.strictest_diet,
            "updated_at": c.updated_at.isoformat(),
            "created_at": c.created_at.isoformat(),
        }
        for c in rows
    ]


def get_conversation_detail(db: Session, user: User, conversation_id: str) -> dict[str, Any]:
    conv = get_user_conversation(db, user, conversation_id)
    messages = db.execute(
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == conv.id)
        .order_by(ConversationMessage.created_at.asc())
    ).scalars().all()
    return {
        "id": conv.id,
        "title": conv.title,
        "mentioned_allergens": list(conv.mentioned_allergens or []),
        "strictest_diet": conv.strictest_diet,
        "pending_confirmation_id": conv.pending_confirmation_id,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "metadata": m.metadata_json,
                "created_at": m.created_at.isoformat(),
            }
            for m in messages
        ],
    }


def add_message(
    db: Session,
    conv: Conversation,
    *,
    role: str,
    content: str,
    metadata: dict[str, Any] | None = None,
) -> ConversationMessage:
    msg = ConversationMessage(
        conversation_id=conv.id,
        role=role,
        content=content,
        metadata_json=metadata,
    )
    db.add(msg)
    db.flush()
    return msg


def delete_conversation(db: Session, user: User, conversation_id: str) -> None:
    conv = get_user_conversation(db, user, conversation_id)
    db.delete(conv)
    db.commit()
