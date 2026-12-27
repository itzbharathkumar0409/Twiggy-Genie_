"""Chat & conversation SSE routes for Genie agent."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.api.deps import get_current_user
from app.db import get_db
from app.models import User
from app.schemas import ChatMessageRequest
from app.services import agent_service, conversation_service

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.get("/conversations")
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"conversations": conversation_service.list_conversations(db, user)}


@router.post("/conversations", status_code=201)
def create_conversation(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = conversation_service.create_conversation(db, user)
    return {"id": conv.id, "title": conv.title}


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return conversation_service.get_conversation_detail(db, user, conversation_id)


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation_service.delete_conversation(db, user, conversation_id)
    return {"deleted": True}


@router.post("/stream")
def stream_chat(
    payload: ChatMessageRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    def generator():
        for evt in agent_service.run_agent_turn_stream(
            db,
            user,
            message=payload.message,
            conversation_id=payload.conversation_id,
        ):
            yield evt

    return EventSourceResponse(generator())
