import os
from typing import Optional
from langgraph.checkpoint.base import BaseCheckpointSaver
from StockPrism.storage.database import BaseDatabaseManager
from StockPrism.utils.logger import get_logger

logger = get_logger(__name__)

_checkpointer: Optional[BaseCheckpointSaver] = None


async def init_checkpointer(manager: BaseDatabaseManager) -> BaseCheckpointSaver:
    """
    Initialize and run setup on the appropriate LangGraph async checkpointer
    matching the application database manager.
    """
    global _checkpointer

    if _checkpointer is not None:
        return _checkpointer

    if manager.engine_type == "postgres":
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        logger.info("Initializing LangGraph AsyncPostgresSaver checkpointer...")
        # PostgresDatabaseManager exposes .pool (AsyncConnectionPool)
        saver = AsyncPostgresSaver(manager.pool)
        await saver.setup()
        _checkpointer = saver
        logger.info("LangGraph AsyncPostgresSaver setup completed successfully.")
    else:
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        logger.info("Initializing LangGraph AsyncSqliteSaver checkpointer...")
        # SqliteDatabaseManager exposes .connection (aiosqlite.Connection)
        saver = AsyncSqliteSaver(manager.connection)
        await saver.setup()
        _checkpointer = saver
        logger.info("LangGraph AsyncSqliteSaver setup completed successfully.")

    return _checkpointer


def get_checkpointer() -> BaseCheckpointSaver:
    """Retrieve initialized checkpointer instance."""
    if _checkpointer is None:
        raise RuntimeError(
            "LangGraph checkpointer is not initialized. Ensure init_checkpointer() is called during startup."
        )
    return _checkpointer


async def delete_thread_checkpoints(thread_id: str) -> None:
    """Delete all checkpoints and writes for a thread from the checkpointer."""
    if _checkpointer is None:
        logger.warning(f"Cannot delete checkpoints for {thread_id}: Checkpointer not initialized.")
        return

    try:
        await _checkpointer.adelete_thread(thread_id)
        logger.info(f"Purged checkpoints for thread {thread_id} successfully.")
    except Exception as e:
        logger.error(f"Error purging checkpoints for thread {thread_id}: {e}")
        # Non-fatal error: logged for operational visibility


async def close_checkpointer() -> None:
    """Clean up checkpointer references upon application shutdown."""
    global _checkpointer
    _checkpointer = None
    logger.info("Checkpointer shutdown completed.")
