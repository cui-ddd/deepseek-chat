from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Conversation, Message, User
from ..schemas import (
    ConversationCreate,
    ConversationOut,
    ConversationRename,
    MessageOut,
)
from ..security import get_current_user

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


def _own(db: Session, conv_id: int, user: User) -> Conversation:
    conv = db.get(Conversation, conv_id)
    if conv is None or conv.user_id != user.id:
        raise HTTPException(404, "会话不存在")
    return conv


@router.get("", response_model=list[ConversationOut])
def list_conversations(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
    ).all()
    return rows


@router.post("", response_model=ConversationOut, status_code=201)
def create_conversation(
    payload: ConversationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conv = Conversation(
        user_id=user.id,
        title=(payload.title or "新对话").strip() or "新对话",
        model=payload.model,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


@router.patch("/{conv_id}", response_model=ConversationOut)
def rename_conversation(
    conv_id: int,
    payload: ConversationRename,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conv = _own(db, conv_id, user)
    conv.title = payload.title.strip() or "新对话"
    db.commit()
    db.refresh(conv)
    return conv


@router.delete("/{conv_id}", status_code=204)
def delete_conversation(
    conv_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conv = _own(db, conv_id, user)
    db.delete(conv)
    db.commit()


@router.get("/{conv_id}/messages", response_model=list[MessageOut])
def list_messages(
    conv_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _own(db, conv_id, user)
    rows = db.scalars(
        select(Message).where(Message.conversation_id == conv_id).order_by(Message.id.asc())
    ).all()
    return rows
