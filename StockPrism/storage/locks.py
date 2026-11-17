import asyncio
from typing import Dict
from StockPrism.utils.logger import get_logger

logger = get_logger(__name__)

# Registry of active thread locks
_thread_locks: Dict[str, asyncio.Lock] = {}
_registry_lock = asyncio.Lock()


async def get_thread_lock(thread_id: str) -> asyncio.Lock:
    """Get or create an asyncio.Lock for a specific thread_id in a thread-safe manner."""
    async with _registry_lock:
        if thread_id not in _thread_locks:
            _thread_locks[thread_id] = asyncio.Lock()
        return _thread_locks[thread_id]


async def release_thread_lock_if_empty(thread_id: str) -> None:
    """Clean up lock object if no tasks are waiting."""
    async with _registry_lock:
        lock = _thread_locks.get(thread_id)
        if lock and not lock.locked():
            _thread_locks.pop(thread_id, None)
