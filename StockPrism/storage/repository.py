from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from StockPrism.storage.database import BaseDatabaseManager
from StockPrism.storage.models import MessageRecord, ThreadRecord
from StockPrism.utils.logger import get_logger

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class StorageRepository:
    """Repository handling all CRUD queries for threads and messages with session isolation."""

    def __init__(self, db: BaseDatabaseManager):
        self.db = db

    # ==================== THREAD METHODS ====================

    async def create_thread(self, thread_id: str, session_hash: str, title: str) -> ThreadRecord:
        """Create a new thread record for the given session."""
        now = _utc_now()
        await self.db.execute(
            """
            INSERT INTO threads (id, session_hash, title, created_at, updated_at)
            VALUES (:id, :session_hash, :title, :created_at, :updated_at)
            """,
            {
                "id": thread_id,
                "session_hash": session_hash,
                "title": title,
                "created_at": now.isoformat(),
                "updated_at": now.isoformat(),
            },
        )
        return ThreadRecord(
            id=thread_id,
            session_hash=session_hash,
            title=title,
            created_at=now,
            updated_at=now,
        )

    async def get_thread(self, thread_id: str, session_hash: str) -> Optional[ThreadRecord]:
        """Fetch a single thread verified by session_hash."""
        row = await self.db.fetch_one(
            """
            SELECT id, session_hash, title, created_at, updated_at
            FROM threads
            WHERE id = :id AND session_hash = :session_hash
            """,
            {"id": thread_id, "session_hash": session_hash},
        )
        if not row:
            return None
        return ThreadRecord(
            id=row["id"],
            session_hash=row["session_hash"],
            title=row["title"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    async def list_threads(self, session_hash: str) -> List[Dict[str, Any]]:
        """List all threads for a session with message counts, sorted newest first."""
        rows = await self.db.fetch_all(
            """
            SELECT 
                t.id, 
                t.title, 
                t.created_at, 
                t.updated_at,
                COUNT(m.id) as message_count
            FROM threads t
            LEFT JOIN messages m ON t.id = m.thread_id
            WHERE t.session_hash = :session_hash
            GROUP BY t.id, t.title, t.created_at, t.updated_at
            ORDER BY t.updated_at DESC
            """,
            {"session_hash": session_hash},
        )
        return rows

    async def update_thread_title(self, thread_id: str, session_hash: str, title: str) -> bool:
        """Rename a thread if owned by session."""
        now = _utc_now_iso()
        row = await self.get_thread(thread_id, session_hash)
        if not row:
            return False

        await self.db.execute(
            """
            UPDATE threads
            SET title = :title, updated_at = :updated_at
            WHERE id = :id AND session_hash = :session_hash
            """,
            {"id": thread_id, "session_hash": session_hash, "title": title, "updated_at": now},
        )
        return True

    async def touch_thread(self, thread_id: str) -> None:
        """Update the updated_at timestamp of a thread when new activity occurs."""
        now = _utc_now_iso()
        await self.db.execute(
            """
            UPDATE threads
            SET updated_at = :updated_at
            WHERE id = :id
            """,
            {"id": thread_id, "updated_at": now},
        )

    async def delete_thread(self, thread_id: str, session_hash: str) -> bool:
        """Delete thread and cascade delete all its messages."""
        row = await self.get_thread(thread_id, session_hash)
        if not row:
            return False

        await self.db.execute(
            """
            DELETE FROM threads
            WHERE id = :id AND session_hash = :session_hash
            """,
            {"id": thread_id, "session_hash": session_hash},
        )
        return True

    # ==================== MESSAGE METHODS ====================

    async def create_message(
        self,
        message_id: str,
        thread_id: str,
        role: str,
        content: str,
        status: str = "completed",
        metadata_json: Optional[str] = None,
        tool_calls_json: Optional[str] = None,
    ) -> MessageRecord:
        """Idempotently insert a message record."""
        now = _utc_now()
        await self.db.execute(
            """
            INSERT INTO messages (
                id, thread_id, role, content, metadata_json, tool_calls_json, status, created_at
            )
            VALUES (
                :id, :thread_id, :role, :content, :metadata_json, :tool_calls_json, :status, :created_at
            )
            """,
            {
                "id": message_id,
                "thread_id": thread_id,
                "role": role,
                "content": content,
                "metadata_json": metadata_json,
                "tool_calls_json": tool_calls_json,
                "status": status,
                "created_at": now.isoformat(),
            },
        )
        return MessageRecord(
            id=message_id,
            thread_id=thread_id,
            role=role,
            content=content,
            metadata_json=metadata_json,
            tool_calls_json=tool_calls_json,
            status=status,
            created_at=now,
        )

    async def update_message(
        self,
        message_id: str,
        content: str,
        status: str,
        metadata_json: Optional[str] = None,
    ) -> None:
        """Update message content and execution status upon streaming completion or interruption."""
        params: Dict[str, Any] = {
            "id": message_id,
            "content": content,
            "status": status,
        }
        if metadata_json is not None:
            params["metadata_json"] = metadata_json
            query = """
            UPDATE messages
            SET content = :content, status = :status, metadata_json = :metadata_json
            WHERE id = :id
            """
        else:
            query = """
            UPDATE messages
            SET content = :content, status = :status
            WHERE id = :id
            """
        await self.db.execute(query, params)

    async def get_messages(self, thread_id: str) -> List[Dict[str, Any]]:
        """Fetch all messages for a thread ordered chronologically."""
        rows = await self.db.fetch_all(
            """
            SELECT id, role, content, metadata_json, status, created_at
            FROM messages
            WHERE thread_id = :thread_id
            ORDER BY created_at ASC
            """,
            {"thread_id": thread_id},
        )
        return rows
