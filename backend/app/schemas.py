from datetime import datetime

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=6, max_length=64)


class LoginIn(BaseModel):
    username: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str


class ConversationOut(BaseModel):
    id: int
    title: str
    model: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ConversationCreate(BaseModel):
    title: str | None = None
    model: str = "deepseek-flash"


class ConversationRename(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    reasoning: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatIn(BaseModel):
    conversation_id: int
    message: str = Field(min_length=1)
    model: str = "deepseek-flash"
    thinking: bool = True
    web_search: bool = False
