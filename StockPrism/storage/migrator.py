from typing import List, Tuple
from StockPrism.storage.database import BaseDatabaseManager
from StockPrism.utils.logger import get_logger

logger = get_logger(__name__)

MIGRATION_VERSION_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

# Ordered list of (version, name, sql_statements)
MIGRATIONS: List[Tuple[int, str, List[str]]] = [
    (
        1,
        "001_initial_schema",
        [
            # Threads table
            """
            CREATE TABLE IF NOT EXISTS threads (
                id VARCHAR(64) PRIMARY KEY,
                session_hash VARCHAR(64) NOT NULL,
                title VARCHAR(255) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """,
            # Index on session_hash + updated_at
            """
            CREATE INDEX IF NOT EXISTS idx_threads_session_updated 
            ON threads (session_hash, updated_at DESC);
            """,
            # Messages table
            """
            CREATE TABLE IF NOT EXISTS messages (
                id VARCHAR(64) PRIMARY KEY,
                thread_id VARCHAR(64) NOT NULL,
                role VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
                content TEXT NOT NULL,
                metadata_json TEXT DEFAULT NULL,
                tool_calls_json TEXT DEFAULT NULL,
                status VARCHAR(20) NOT NULL DEFAULT 'completed' CHECK (status IN ('streaming', 'completed', 'interrupted', 'error')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_messages_thread 
                    FOREIGN KEY (thread_id) 
                    REFERENCES threads(id) 
                    ON DELETE CASCADE
            );
            """,
            # Index on thread_id + created_at
            """
            CREATE INDEX IF NOT EXISTS idx_messages_thread_created 
            ON messages (thread_id, created_at ASC);
            """,
        ],
    ),
]


async def run_migrations(manager: BaseDatabaseManager) -> None:
    """Run pending database migrations idempotently in order."""
    # Ensure migrations tracking table exists
    await manager.execute(MIGRATION_VERSION_TABLE)

    # Fetch already applied migration versions
    applied_rows = await manager.fetch_all("SELECT version FROM schema_migrations")
    applied_versions = {row["version"] for row in applied_rows}

    for version, name, statements in MIGRATIONS:
        if version in applied_versions:
            continue

        logger.info(f"Applying database migration {version}: {name}...")
        async with manager.transaction() as tx_conn:
            for stmt in statements:
                await manager.execute_in_tx(tx_conn, stmt.strip())

            # Record migration as applied
            await manager.execute_in_tx(
                tx_conn,
                "INSERT INTO schema_migrations (version, name) VALUES (:version, :name)",
                {"version": version, "name": name},
            )
        logger.info(f"Migration {version}: {name} applied successfully.")
