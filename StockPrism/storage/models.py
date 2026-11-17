from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


@dataclass
class ThreadRecord:
    id: str
    session_hash: str
    title: str
    created_at: datetime
    updated_at: datetime


@dataclass
class MessageRecord:
    id: str
    thread_id: str
    role: str
    content: str
    metadata_json: Optional[str]
    tool_calls_json: Optional[str]
    status: str
    created_at: datetime


# API Models
class CreateThreadRequest(BaseModel):
    id: Optional[str] = Field(default=None, description="Optional custom thread ID (UUIDv4)")
    title: Optional[str] = Field(default="New Conversation", description="Conversation title")


class UpdateThreadRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255, description="Updated conversation title")


class ThreadSummary(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    message_count: int = 0


class ThreadListResponse(BaseModel):
    threads: List[ThreadSummary]


class MessageResponse(BaseModel):
    id: str
    role: str
    content: str
    metadata_json: Optional[str] = None
    status: str = "completed"
    created_at: str


class ThreadDetailResponse(BaseModel):
    thread_id: str
    title: str
    created_at: str
    updated_at: str
    messages: List[MessageResponse]
