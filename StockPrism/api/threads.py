import hashlib
import re
import uuid
from typing import Optional
from fastapi import APIRouter, Header, HTTPException, status
from StockPrism.storage.database import db_manager
from StockPrism.storage.repository import StorageRepository
from StockPrism.storage.checkpointer import delete_thread_checkpoints
from StockPrism.storage.models import (
    CreateThreadRequest,
    UpdateThreadRequest,
    ThreadListResponse,
    ThreadSummary,
    ThreadDetailResponse,
    MessageResponse,
)
from StockPrism.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter()

HEX_64_REGEX = re.compile(r"^[0-9a-fA-F]{64}$")


def validate_and_hash_session_token(token: Optional[str]) -> str:
    """Validate 256-bit hexadecimal session token and return its SHA-256 digest."""
    if not token or not HEX_64_REGEX.match(token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Valid 64-character hexadecimal X-Session-Token header is required.",
        )
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@router.get("", response_model=ThreadListResponse)
async def list_threads(x_session_token: Optional[str] = Header(None)):
    """List all conversation threads belonging to the authenticated session."""
    session_hash = validate_and_hash_session_token(x_session_token)
    repo = StorageRepository(db_manager)
    rows = await repo.list_threads(session_hash)
    
    threads = [
        ThreadSummary(
            id=r["id"],
            title=r["title"],
            created_at=str(r["created_at"]),
            updated_at=str(r["updated_at"]),
            message_count=r["message_count"],
        )
        for r in rows
    ]
    return ThreadListResponse(threads=threads)


@router.post("", response_model=ThreadSummary, status_code=status.HTTP_201_CREATED)
async def create_thread(
    request: CreateThreadRequest,
    x_session_token: Optional[str] = Header(None),
):
    """Create a new conversation thread."""
    session_hash = validate_and_hash_session_token(x_session_token)
    repo = StorageRepository(db_manager)
    
    thread_id = request.id or f"th_{uuid.uuid4()}"
    title = request.title or "New Conversation"
    
    # Check if thread already exists
    existing = await repo.get_thread(thread_id, session_hash)
    if existing:
        return ThreadSummary(
            id=existing.id,
            title=existing.title,
            created_at=str(existing.created_at),
            updated_at=str(existing.updated_at),
            message_count=0,
        )
        
    created = await repo.create_thread(thread_id, session_hash, title)
    return ThreadSummary(
        id=created.id,
        title=created.title,
        created_at=str(created.created_at),
        updated_at=str(created.updated_at),
        message_count=0,
    )


@router.get("/{thread_id}", response_model=ThreadDetailResponse)
async def get_thread_detail(
    thread_id: str,
    x_session_token: Optional[str] = Header(None),
):
    """Fetch full conversation thread and all completed/interrupted messages."""
    session_hash = validate_and_hash_session_token(x_session_token)
    repo = StorageRepository(db_manager)
    
    thread = await repo.get_thread(thread_id, session_hash)
    if not thread:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation thread '{thread_id}' not found.",
        )
        
    messages_data = await repo.get_messages(thread_id)
    messages = [
        MessageResponse(
            id=m["id"],
            role=m["role"],
            content=m["content"],
            metadata_json=m["metadata_json"],
            status=m["status"],
            created_at=str(m["created_at"]),
        )
        for m in messages_data
    ]
    
    return ThreadDetailResponse(
        thread_id=thread.id,
        title=thread.title,
        created_at=str(thread.created_at),
        updated_at=str(thread.updated_at),
        messages=messages,
    )


@router.patch("/{thread_id}", response_model=ThreadSummary)
async def rename_thread(
    thread_id: str,
    request: UpdateThreadRequest,
    x_session_token: Optional[str] = Header(None),
):
    """Rename a conversation thread."""
    session_hash = validate_and_hash_session_token(x_session_token)
    repo = StorageRepository(db_manager)
    
    updated = await repo.update_thread_title(thread_id, session_hash, request.title.strip())
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation thread '{thread_id}' not found.",
        )
        
    thread = await repo.get_thread(thread_id, session_hash)
    return ThreadSummary(
        id=thread.id,
        title=thread.title,
        created_at=str(thread.created_at),
        updated_at=str(thread.updated_at),
        message_count=0,
    )


@router.delete("/{thread_id}")
async def delete_thread(
    thread_id: str,
    x_session_token: Optional[str] = Header(None),
):
    """Delete a conversation thread, cascading messages and checkpointer state."""
    session_hash = validate_and_hash_session_token(x_session_token)
    repo = StorageRepository(db_manager)
    
    # 1. Delete checkpoints from LangGraph checkpointer first
    await delete_thread_checkpoints(thread_id)
    
    # 2. Delete thread from repository (cascades to messages table)
    deleted = await repo.delete_thread(thread_id, session_hash)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation thread '{thread_id}' not found.",
        )
        
    return {"success": True, "deleted_id": thread_id}
